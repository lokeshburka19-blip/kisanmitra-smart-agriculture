import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

from app.core.config import get_settings
from app.db.database import db_manager
from app.db.repository import agri_repository
from app.services.location_service import haversine_km, location_service

logger = logging.getLogger(__name__)


class NearbyMandiService:
    """
    Nearby Mandi Price Finder & Selling Decision Support.
    Strictly distinguishes stored MySQL records from verified live API prices.
    """

    def __init__(self):
        self.settings = get_settings()
        self.api_base_url = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

    def find_nearby_mandis(
        self,
        commodity: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        village_or_pin: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        max_distance_km: Optional[float] = None,
        sort_by: str = "distance",
        quantity_quintals: float = 10.0,
        transport_cost_per_km: float = 0.0,
        flat_transport_cost: Optional[float] = None,
        only_selected_state: bool = False,
    ) -> Dict[str, Any]:
        resolved_loc = location_service.resolve(
            state=state,
            district=district,
            village_or_pin=village_or_pin,
            latitude=latitude,
            longitude=longitude,
        )
        farmer_lat = resolved_loc["latitude"]
        farmer_lon = resolved_loc["longitude"]

        db_status = db_manager.get_status()
        live_notice = None
        live_records_used = False

        # Live API is ONLY used if explicitly enabled & permitted and API key is configured
        live_rows: List[Dict[str, Any]] = []
        if self.settings.ENABLE_LIVE_MARKET_API and self.settings.DATA_GOV_IN_API_KEY:
            live_rows = self._fetch_verified_live_prices(commodity=commodity, state=state)
            if live_rows:
                live_records_used = True
            else:
                live_notice = (
                    "Verified live mandi API returned no matching records or timed out. "
                    "Showing latest stored records from database instead."
                )
        elif self.settings.ENABLE_LIVE_MARKET_API and not self.settings.DATA_GOV_IN_API_KEY:
            live_notice = (
                "Live market API is enabled in config but DATA_GOV_IN_API_KEY is not set. "
                "Showing latest stored prices from database."
            )
        else:
            live_notice = (
                "External live price APIs are disabled. Prices shown below are the latest "
                "stored records maintained in the database (not real-time live feeds)."
            )

        state_filter = state if only_selected_state and state else None
        stored_rows = agri_repository.get_mandis_with_latest_prices(
            commodity=commodity,
            state=state_filter,
        )

        # If commodity not found in selected state, fall back to all states for that commodity
        note_messages: List[str] = []
        if not stored_rows and state_filter:
            stored_rows = agri_repository.get_mandis_with_latest_prices(commodity=commodity)
            if stored_rows:
                note_messages.append(
                    f"No stored mandi records found for '{commodity}' in {state}; "
                    "showing nearest mandis from neighbouring states."
                )

        # Merge live API prices into stored mandi coordinates if live_rows fetched
        live_by_market = {
            (r["market"].lower(), r["commodity"].lower()): r for r in live_rows
        }

        enriched: List[Dict[str, Any]] = []
        now = datetime.now()
        for row in stored_rows:
            dist = haversine_km(
                farmer_lat, farmer_lon,
                float(row["latitude"]), float(row["longitude"]),
            )
            if max_distance_km is not None and dist > max_distance_km:
                continue

            key = (row["mandi_name"].lower(), row["commodity"].lower())
            if key in live_by_market:
                lr = live_by_market[key]
                min_p = float(lr["min_price"])
                max_p = float(lr["max_price"])
                modal_p = float(lr["modal_price"])
                observed_at = lr["observed_at"]
                data_source = "Verified Live Source (data.gov.in AGMARKNET)"
                is_live = True
            else:
                min_p = float(row["min_price"])
                max_p = float(row["max_price"])
                modal_p = float(row["modal_price"])
                observed_at = str(row["observed_at"])
                is_live = bool(row.get("is_live", 0))
                if db_status["backend"] == "mysql":
                    data_source = "Latest Stored Price (MySQL)"
                else:
                    data_source = "Latest Stored Price (Local SQLite Fallback)"

            freshness_status, delay_note = self._assess_freshness(observed_at, is_live)

            if flat_transport_cost is not None and flat_transport_cost >= 0:
                est_transport = round(float(flat_transport_cost), 2)
            elif transport_cost_per_km > 0:
                est_transport = round(dist * float(transport_cost_per_km), 2)
            else:
                est_transport = 0.0

            gross_amount = round(modal_p * float(quantity_quintals), 2)
            net_amount = round(gross_amount - est_transport, 2)

            enriched.append({
                "mandi_id": row["mandi_id"],
                "mandi_name": row["mandi_name"],
                "market_type": row.get("market_type", "APMC Regulated Mandi"),
                "state": row["state"],
                "district": row["district"],
                "town_or_village": row["town_or_village"],
                "pincode": row["pincode"],
                "address": row["address"],
                "contact_phone": row.get("contact_phone", ""),
                "distance_km": dist,
                "commodity": row["commodity"],
                "latest_price": modal_p,
                "min_price": min_p,
                "max_price": max_p,
                "modal_price": modal_p,
                "price_per_kg": round(modal_p / 100.0, 2),
                "unit": row.get("unit", "INR/quintal"),
                "observed_at": observed_at,
                "price_date": str(row.get("price_date", observed_at[:10])),
                "data_source": data_source,
                "is_live": is_live,
                "freshness_status": freshness_status,
                "delay_note": delay_note,
                "estimated_transport_cost": est_transport,
                "gross_selling_amount": gross_amount,
                "estimated_net_amount": net_amount,
            })

        # Sort according to farmer selection
        sort_key = (sort_by or "distance").lower()
        if sort_key in ("modal_price", "highest_price", "price"):
            enriched.sort(key=lambda x: (-x["modal_price"], x["distance_km"]))
        elif sort_key in ("updated", "latest", "date"):
            enriched.sort(key=lambda x: (x["observed_at"], -x["modal_price"]), reverse=True)
        elif sort_key in ("net_amount", "best_net"):
            enriched.sort(key=lambda x: (-x["estimated_net_amount"], x["distance_km"]))
        else:
            enriched.sort(key=lambda x: (x["distance_km"], -x["modal_price"]))

        selling_support = self._build_selling_decision_support(
            enriched,
            quantity_quintals=quantity_quintals,
            transport_cost_per_km=transport_cost_per_km,
            flat_transport_cost=flat_transport_cost,
        )

        return {
            "farmer_location": resolved_loc,
            "commodity_filter": commodity,
            "total_mandis": len(enriched),
            "mandis": enriched,
            "selling_decision_support": selling_support,
            "data_source_summary": {
                "database_backend": db_status["label"],
                "live_api_enabled": self.settings.ENABLE_LIVE_MARKET_API,
                "live_records_used": live_records_used,
                "notice": live_notice,
                "notes": note_messages,
                "last_updated": enriched[0]["observed_at"] if enriched else None,
            },
            "available_commodities": agri_repository.get_available_commodities(),
            "disclaimer": (
                "Market prices are indicative based on stored or reported mandi records and can change daily. "
                "Always verify today's rate with the mandi secretary or e-NAM before transporting produce."
            ),
        }

    def _assess_freshness(self, observed_at: str, is_live: bool) -> tuple[str, str]:
        try:
            obs_dt = datetime.strptime(observed_at[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                obs_dt = datetime.strptime(observed_at[:10], "%Y-%m-%d")
            except ValueError:
                return "unavailable", "Observation timestamp could not be verified"

        age_hours = (datetime.now() - obs_dt).total_seconds() / 3600.0
        if not is_live:
            if age_hours > 48:
                return "stored_historical", f"Stored record ({int(age_hours // 24)} days old; not live)"
            return "stored_recent", "Latest stored price in database (not a live real-time feed)"
        if age_hours > 24:
            return "delayed", f"Delayed live feed ({int(age_hours)} hours since last report)"
        return "live", "Verified live report within 24 hours"

    def _build_selling_decision_support(
        self,
        mandis: List[Dict[str, Any]],
        quantity_quintals: float,
        transport_cost_per_km: float,
        flat_transport_cost: Optional[float],
    ) -> Optional[Dict[str, Any]]:
        if not mandis:
            return None

        highest_price_mandi = max(mandis, key=lambda m: m["modal_price"])
        nearest_mandi = min(mandis, key=lambda m: m["distance_km"])
        best_net_mandi = max(mandis, key=lambda m: m["estimated_net_amount"])

        price_diff_per_qtl = round(highest_price_mandi["modal_price"] - nearest_mandi["modal_price"], 2)
        gross_diff_total = round(price_diff_per_qtl * quantity_quintals, 2)
        transport_entered = (transport_cost_per_km > 0) or (flat_transport_cost is not None and flat_transport_cost > 0)

        if not transport_entered:
            advice = (
                f"Highest stored modal price is ₹{highest_price_mandi['modal_price']}/quintal at "
                f"{highest_price_mandi['mandi_name']} ({highest_price_mandi['distance_km']} km away), "
                f"while the nearest mandi is {nearest_mandi['mandi_name']} ({nearest_mandi['distance_km']} km away, "
                f"₹{nearest_mandi['modal_price']}/quintal). Enter your transportation cost per km or flat expense "
                "to compare true net earnings before choosing where to sell."
            )
        elif best_net_mandi["mandi_id"] == nearest_mandi["mandi_id"] and highest_price_mandi["mandi_id"] != nearest_mandi["mandi_id"]:
            advice = (
                f"Selling at nearest mandi ({nearest_mandi['mandi_name']}, {nearest_mandi['distance_km']} km) gives higher net "
                f"return (₹{nearest_mandi['estimated_net_amount']:,.0f}) than {highest_price_mandi['mandi_name']} "
                f"(₹{highest_price_mandi['estimated_net_amount']:,.0f}) after accounting for ₹{highest_price_mandi['estimated_transport_cost']:,.0f} "
                f"vs ₹{nearest_mandi['estimated_transport_cost']:,.0f} in transport."
            )
        else:
            advice = (
                f"Best estimated net selling amount is ₹{best_net_mandi['estimated_net_amount']:,.0f} at "
                f"{best_net_mandi['mandi_name']} ({best_net_mandi['distance_km']} km away) after deducting "
                f"₹{best_net_mandi['estimated_transport_cost']:,.0f} in estimated transport cost for {quantity_quintals} quintals."
            )

        return {
            "quantity_quintals": quantity_quintals,
            "transport_cost_entered": transport_entered,
            "highest_modal_price_mandi": {
                "mandi_name": highest_price_mandi["mandi_name"],
                "district": highest_price_mandi["district"],
                "state": highest_price_mandi["state"],
                "distance_km": highest_price_mandi["distance_km"],
                "modal_price": highest_price_mandi["modal_price"],
                "estimated_transport_cost": highest_price_mandi["estimated_transport_cost"],
                "estimated_net_amount": highest_price_mandi["estimated_net_amount"],
            },
            "nearest_mandi": {
                "mandi_name": nearest_mandi["mandi_name"],
                "district": nearest_mandi["district"],
                "state": nearest_mandi["state"],
                "distance_km": nearest_mandi["distance_km"],
                "modal_price": nearest_mandi["modal_price"],
                "estimated_transport_cost": nearest_mandi["estimated_transport_cost"],
                "estimated_net_amount": nearest_mandi["estimated_net_amount"],
            },
            "best_net_return_mandi": {
                "mandi_name": best_net_mandi["mandi_name"],
                "district": best_net_mandi["district"],
                "state": best_net_mandi["state"],
                "distance_km": best_net_mandi["distance_km"],
                "modal_price": best_net_mandi["modal_price"],
                "estimated_transport_cost": best_net_mandi["estimated_transport_cost"],
                "estimated_net_amount": best_net_mandi["estimated_net_amount"],
            },
            "price_difference_per_quintal": price_diff_per_qtl,
            "gross_difference_for_quantity": gross_diff_total,
            "decision_summary": advice,
        }

    def _fetch_verified_live_prices(
        self, commodity: Optional[str] = None, state: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        try:
            params: Dict[str, Any] = {
                "api-key": self.settings.DATA_GOV_IN_API_KEY,
                "format": "json",
                "limit": 200,
            }
            if commodity:
                params["filters[commodity]"] = commodity
            if state:
                params["filters[state]"] = state

            resp = requests.get(self.api_base_url, params=params, timeout=8)
            resp.raise_for_status()
            payload = resp.json()
            records = payload.get("records") or []
            parsed = []
            for r in records:
                arrival = r.get("arrival_date") or datetime.now().strftime("%Y-%m-%d")
                parsed.append({
                    "market": r.get("market", ""),
                    "commodity": r.get("commodity", "").lower(),
                    "min_price": float(r.get("min_price", 0) or 0),
                    "max_price": float(r.get("max_price", 0) or 0),
                    "modal_price": float(r.get("modal_price", 0) or 0),
                    "observed_at": f"{arrival} 09:00:00",
                })
            return parsed
        except Exception as exc:
            logger.warning(f"Live mandi API unavailable: {exc}")
            return []


nearby_mandi_service = NearbyMandiService()
