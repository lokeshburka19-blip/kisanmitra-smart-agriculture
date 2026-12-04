import json
import logging
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.db.repository import agri_repository
from app.schemas.crop import (
    ClimateAnalysisInput,
    DiseasePreventionInput,
    FertilizerRecommendationInput,
    IrrigationRecommendationInput,
    ProfitEstimationInput,
    SeasonRecommendationInput,
)
from app.services.climate_service import climate_analysis_service
from app.services.crop_model import crop_model_service
from app.services.disease_service import disease_prevention_service
from app.services.fertilizer_service import fertilizer_recommendation_service
from app.services.irrigation_service import irrigation_recommendation_service
from app.services.location_service import haversine_km, location_service
from app.services.mandi_service import nearby_mandi_service
from app.services.profit_service import DEFAULT_COSTS, DEFAULT_PRICES_PER_KG, DEFAULT_YIELDS, profit_estimation_service
from app.services.season_service import season_recommendation_service

logger = logging.getLogger(__name__)


class FarmerAdvisorService:
    """High-level farmer-friendly decision support combining ML, soil, season, shops, mandis & profit."""

    def __init__(self):
        self.settings = get_settings()
        self.crop_profiles = self._load_crop_profiles()

    def _load_crop_profiles(self) -> Dict[str, Any]:
        try:
            if self.settings.CROP_PROFILES_PATH.exists():
                return json.loads(self.settings.CROP_PROFILES_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.error(f"Error loading crop profiles: {exc}")
        return {}

    def list_supported_crops(self) -> List[Dict[str, str]]:
        crops = sorted(self.crop_profiles.keys())
        return [
            {
                "id": c,
                "name": self.crop_profiles[c].get("display_name", c.title()),
                "category": self.crop_profiles[c].get("category", "Crop"),
            }
            for c in crops
        ]

    def analyze_soil(
        self,
        N: float,
        P: float,
        K: float,
        ph: float,
        soil_type: str = "loamy",
        target_crop: Optional[str] = None,
    ) -> Dict[str, Any]:
        soil_t = soil_type.lower()
        n_level = "Low" if N < 50 else "Medium" if N <= 110 else "High"
        p_level = "Low" if P < 25 else "Medium" if P <= 60 else "High"
        k_level = "Low" if K < 30 else "Medium" if K <= 80 else "High"

        if ph < 5.5:
            ph_status = "Acidic"
            ph_advice = "Soil is acidic. Mixing agricultural lime with compost before sowing helps crops absorb nutrients better."
        elif ph > 7.8:
            ph_status = "Alkaline"
            ph_advice = "Soil is alkaline. Apply gypsum, farmyard manure (FYM), or green manure to improve soil health."
        else:
            ph_status = "Healthy / Neutral"
            ph_advice = "Soil pH is ideal for most Indian crops. Keep adding organic compost every season."

        crop_suitability = None
        if target_crop:
            c_key = target_crop.lower()
            prof = self.crop_profiles.get(c_key)
            if prof:
                checks = []
                score = 0
                max_score = 5

                suitable_soils = [s.lower() for s in prof.get("suitable_soils", ["loamy"])]
                soil_match = soil_t in suitable_soils
                if soil_match:
                    score += 1
                checks.append({
                    "parameter": "Soil Type",
                    "your_value": soil_t.title(),
                    "ideal_range": ", ".join(s.title() for s in suitable_soils),
                    "status": "Suitable" if soil_match else "Needs Extra Care",
                })

                for label, val, key in [
                    ("Soil pH", ph, "ideal_ph"),
                    ("Nitrogen (N)", N, "ideal_n"),
                    ("Phosphorus (P)", P, "ideal_p"),
                    ("Potassium (K)", K, "ideal_k"),
                ]:
                    lo, hi = prof.get(key, [0, 100])
                    in_ideal = lo <= val <= hi
                    near_ideal = (lo * 0.7) <= val <= (hi * 1.25)
                    if in_ideal:
                        score += 1
                        st = "Ideal"
                    elif near_ideal:
                        score += 0.5
                        st = "Acceptable (Adjust Fertilizer)"
                    else:
                        st = "Low" if val < lo else "High"
                    checks.append({
                        "parameter": label,
                        "your_value": val,
                        "ideal_range": f"{lo} - {hi}",
                        "status": st,
                    })

                if score >= 4:
                    verdict = "Suitable"
                    summary = f"Your {soil_t} soil is a good match for {c_key.title()}."
                elif score >= 2.5:
                    verdict = "Moderately Suitable (Needs Care)"
                    summary = (
                        f"Your soil can grow {c_key.title()}, provided you follow the recommended "
                        "fertilizer and organic manure plan."
                    )
                else:
                    verdict = "Not Ideal"
                    summary = (
                        f"Your current soil values differ significantly from what {c_key.title()} prefers. "
                        "Consider soil improvement or a better-matched crop."
                    )

                crop_suitability = {
                    "crop": c_key.title(),
                    "verdict": verdict,
                    "score_out_of_5": round(score, 1),
                    "summary": summary,
                    "checks": checks,
                }

        # Recommend top matching crops based on soil profile
        matching_crops = []
        for c_key, prof in self.crop_profiles.items():
            s_ok = soil_t in [s.lower() for s in prof.get("suitable_soils", [])]
            ph_lo, ph_hi = prof.get("ideal_ph", [5.5, 7.5])
            if s_ok and (ph_lo - 0.3) <= ph <= (ph_hi + 0.3):
                matching_crops.append(c_key.title())

        return {
            "soil_type": soil_t.title(),
            "nutrients": {
                "N": {"value": N, "level": n_level},
                "P": {"value": P, "level": p_level},
                "K": {"value": K, "level": k_level},
            },
            "ph": {"value": ph, "status": ph_status, "advice": ph_advice},
            "crop_suitability": crop_suitability,
            "naturally_fitting_crops": matching_crops[:8],
            "practical_soil_tips": [
                "Get a Soil Health Card test from your nearest Krishi Vigyan Kendra (KVK) every 2 years.",
                "Apply well-rotted FYM or Vermicompost before sowing to improve moisture retention.",
                ph_advice,
            ],
        }

    def get_crop_information(
        self,
        crop: str,
        state: str = "Andhra Pradesh",
        soil_type: str = "loamy",
        N: float = 70,
        P: float = 40,
        K: float = 40,
        ph: float = 6.5,
        area_ha: float = 1.0,
    ) -> Dict[str, Any]:
        c_key = crop.lower().strip()
        profile = self.crop_profiles.get(c_key, {
            "display_name": c_key.title(),
            "category": "Agricultural Crop",
            "suitable_soils": ["loamy", "alluvial"],
            "ideal_n": [60, 120],
            "ideal_p": [30, 60],
            "ideal_k": [30, 60],
            "ideal_ph": [6.0, 7.5],
            "expected_yield_kg_per_ha": [2000, 3500],
            "typical_cost_per_ha_inr": 25000,
            "indicative_price_per_quintal": 2500,
            "summary": f"General cultivation guide for {c_key.title()}.",
            "key_risks": ["Weather variability and market price changes can affect actual income."],
            "farmer_tips": ["Consult your local KVK or agriculture officer for region-specific varieties."],
        })

        season_info = season_recommendation_service.get_crop_calendar(c_key) or {}
        soil_check = self.analyze_soil(N=N, P=P, K=K, ph=ph, soil_type=soil_type, target_crop=c_key)
        fert_info = fertilizer_recommendation_service.recommend(
            FertilizerRecommendationInput(crop=c_key, soil_type=soil_type, soil_ph=ph, N=N, P=P, K=K, area_ha=area_ha)
        )
        profit_info = profit_estimation_service.estimate(
            ProfitEstimationInput(crop=c_key, land_area_ha=area_ha, expected_yield_per_ha=0, market_price_per_kg=0)
        )
        irrigation_info = irrigation_recommendation_service.recommend(
            IrrigationRecommendationInput(
                crop=c_key, soil_type=soil_type, temperature=27, humidity=65, rainfall=30, growth_stage="vegetative"
            )
        )
        disease_info = disease_prevention_service.recommend(
            DiseasePreventionInput(
                crop=c_key, temperature=27, humidity=75, rainfall=40, growth_stage="vegetative",
                season=(season_info.get("seasons") or ["kharif"])[0],
            )
        )
        mandis_info = nearby_mandi_service.find_nearby_mandis(commodity=c_key, state=state, sort_by="modal_price")

        y_range = profile.get("expected_yield_kg_per_ha", [2000, 3500])
        est = profit_info.estimates[0]
        top_mandi = mandis_info["mandis"][0] if mandis_info["mandis"] else None

        return {
            "crop": c_key,
            "display_name": profile.get("display_name", c_key.title()),
            "category": profile.get("category", "Crop"),
            "summary": profile.get("summary", ""),
            "ten_farmer_answers": {
                "1_which_crop": f"{profile.get('display_name', c_key.title())} — {profile.get('summary', '')}",
                "2_soil_suitable": soil_check["crop_suitability"],
                "3_best_season": {
                    "seasons": season_info.get("seasons", ["Consult local calendar"]),
                    "sowing": season_info.get("sowing", "Regional sowing window"),
                    "harvesting": season_info.get("harvesting", "Regional harvest window"),
                    "suitable_states": season_info.get("suitable_states", [state]),
                    "temperature_range": season_info.get("temperature_range", "20-32°C"),
                    "rainfall_requirement": season_info.get("rainfall_requirement", "500-900 mm"),
                },
                "4_fertilizers": {
                    "organic": [o.model_dump() for o in fert_info.organic_fertilizers],
                    "chemical": [c.model_dump() for c in fert_info.chemical_fertilizers],
                    "npk_recommendation": fert_info.npk_recommendation,
                    "ph_management": fert_info.ph_management,
                },
                "5_cultivation_cost": {
                    "area_ha": area_ha,
                    "area_acres": round(area_ha * 2.471, 2),
                    "seed_inr": est.seed_expenses,
                    "fertilizer_inr": est.fertilizer_expenses,
                    "labour_inr": est.labour_expenses,
                    "irrigation_inr": est.irrigation_expenses,
                    "other_inr": est.other_expenses,
                    "total_cost_inr": est.total_expenses,
                },
                "6_potential_yield": {
                    "indicative_range_kg_per_ha": y_range,
                    "indicative_range_quintals_per_acre": [round(y_range[0] / 247.1, 1), round(y_range[1] / 247.1, 1)],
                    "note": "Indicative average only; actual harvest depends on seed variety, rainfall, and timely care.",
                },
                "7_expected_profit_or_loss": {
                    "estimated_revenue_inr": est.total_revenue,
                    "estimated_expenses_inr": est.total_expenses,
                    "estimated_net_profit_inr": est.net_profit,
                    "break_even_price_per_kg": est.break_even_price_per_kg,
                    "note": "Indicative calculation—profit is NOT guaranteed.",
                },
                "8_best_nearby_mandi": top_mandi,
                "9_where_to_buy_fertilizer": self.find_nearby_fertilizer_shops(state=state)["shops"][:3],
                "10_cultivation_risks": {
                    "practical_risks": profile.get("key_risks", []),
                    "major_diseases": [d.model_dump() for d in disease_info.diseases[:3]],
                    "major_pests": [p.model_dump() for p in disease_info.pests[:3]],
                    "irrigation_guidance": irrigation_info.irrigation_schedule.model_dump(),
                    "critical_water_stages": irrigation_info.critical_periods,
                },
            },
            "farmer_tips": profile.get("farmer_tips", []),
            "disclaimer": (
                "Yields, cultivation expenses, profits, and market prices shown are indicative planning estimates, "
                "not guaranteed outcomes."
            ),
        }

    def find_nearby_fertilizer_shops(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
        village_or_pin: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        organic_only: bool = False,
        fertilizer_query: Optional[str] = None,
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

        rows = agri_repository.get_fertilizer_shops(
            state=state if only_selected_state else None,
            organic_only=organic_only,
        )
        if not rows and only_selected_state:
            rows = agri_repository.get_fertilizer_shops(organic_only=organic_only)

        q = (fertilizer_query or "").strip().lower()
        enriched = []
        for s in rows:
            ferts = s.get("available_fertilizers", [])
            if q and not any(q in f.lower() for f in ferts):
                continue
            dist = haversine_km(farmer_lat, farmer_lon, float(s["latitude"]), float(s["longitude"]))
            enriched.append({
                "id": s["id"],
                "shop_name": s["shop_name"],
                "shop_type": s["shop_type"],
                "state": s["state"],
                "district": s["district"],
                "town_or_village": s["town_or_village"],
                "pincode": s["pincode"],
                "address": s["address"],
                "distance_km": dist,
                "phone": s.get("phone", ""),
                "timings": s.get("timings", "9:00 AM - 6:00 PM (Mon-Sat)"),
                "available_fertilizers": ferts,
                "supports_organic": bool(s.get("supports_organic", 1)),
            })

        enriched.sort(key=lambda x: (x["distance_km"], x["shop_name"]))
        return {
            "farmer_location": resolved_loc,
            "total_shops": len(enriched),
            "shops": enriched,
            "tip": "Prefer government/cooperative centers (PACS, IFFCO, MARKFED, KVK, RBK) for subsidized MRP urea/DAP and authentic biofertilizers.",
        }

    def get_dashboard_overview(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
        village_or_pin: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        soil_type: str = "loamy",
        N: float = 90.0,
        P: float = 42.0,
        K: float = 43.0,
        ph: float = 6.5,
        temperature: float = 25.0,
        humidity: float = 75.0,
        rainfall: float = 150.0,
        land_area_ha: float = 1.0,
        save_history: bool = False,
    ) -> Dict[str, Any]:
        loc = location_service.resolve(
            state=state,
            district=district,
            village_or_pin=village_or_pin,
            latitude=latitude,
            longitude=longitude,
        )
        effective_soil = soil_type or loc.get("typical_soil_type", "loamy")

        # 1. Crop recommendation
        pred = crop_model_service.predict({
            "N": N, "P": P, "K": K,
            "temperature": temperature, "humidity": humidity,
            "ph": ph, "rainfall": rainfall,
        })
        rec_crop = pred["recommended_crop"].lower()

        # 2. Soil condition summary
        soil_summary = self.analyze_soil(N=N, P=P, K=K, ph=ph, soil_type=effective_soil, target_crop=rec_crop)

        # 3. Season & practical explanation
        season_resp = season_recommendation_service.recommend(
            SeasonRecommendationInput(state=loc["state"], district=loc["district"], crop=rec_crop)
        )

        # 4. Fertilizer recommendations
        fert_resp = fertilizer_recommendation_service.recommend(
            FertilizerRecommendationInput(
                crop=rec_crop, soil_type=effective_soil, soil_ph=ph, N=N, P=P, K=K, area_ha=land_area_ha
            )
        )

        # 5. Profit & cultivation expenses
        profit_resp = profit_estimation_service.estimate(
            ProfitEstimationInput(crop=rec_crop, land_area_ha=land_area_ha, expected_yield_per_ha=0, market_price_per_kg=0)
        )
        est = profit_resp.estimates[0]

        # 6. Nearby mandis & latest stored prices
        mandi_resp = nearby_mandi_service.find_nearby_mandis(
            commodity=rec_crop,
            state=loc["state"],
            district=loc["district"],
            latitude=loc["latitude"],
            longitude=loc["longitude"],
            sort_by="distance",
        )
        if not mandi_resp["mandis"]:
            mandi_resp = nearby_mandi_service.find_nearby_mandis(
                latitude=loc["latitude"],
                longitude=loc["longitude"],
                sort_by="distance",
            )

        # 7. Nearby fertilizer shops
        shops_resp = self.find_nearby_fertilizer_shops(
            state=loc["state"],
            district=loc["district"],
            latitude=loc["latitude"],
            longitude=loc["longitude"],
        )

        # 8. Simple climate stability check (no ML jargon)
        climate_resp = climate_analysis_service.analyze(
            ClimateAnalysisInput(
                N=N, P=P, K=K, temperature=temperature, humidity=humidity, ph=ph, rainfall=rainfall,
                scenarios=["current", "rcp45", "rcp85"],
            )
        )

        if save_history:
            try:
                agri_repository.save_prediction_history({
                    "state": loc["state"],
                    "district": loc["district"],
                    "village_or_pin": loc.get("pincode") or loc.get("town_or_village", ""),
                    "soil_type": effective_soil,
                    "N": N, "P": P, "K": K, "ph": ph,
                    "temperature": temperature, "humidity": humidity, "rainfall": rainfall,
                    "land_area_ha": land_area_ha,
                    "recommended_crop": pred["recommended_crop"],
                    "confidence": pred["confidence"],
                    "reliable": pred["reliable"],
                    "top3": pred["top3"],
                    "estimated_cost_inr": est.total_expenses,
                    "estimated_profit_inr": est.net_profit,
                    "notes": f"Season: {season_resp.current_season}",
                })
            except Exception as exc:
                logger.warning(f"Failed to save prediction history: {exc}")

        profile = self.crop_profiles.get(rec_crop, {})
        plain_reasons = [
            f"Matches your {effective_soil} soil (pH {ph}) and weather ({temperature}°C, {rainfall} mm rain).",
            profile.get("summary", "Suitable for your local growing conditions."),
        ]
        if pred["warnings"]:
            plain_reasons.append("Caution: " + "; ".join(pred["warnings"]))

        return {
            "selected_location": loc,
            "current_season": season_resp.current_season,
            "soil_condition_summary": soil_summary,
            "recommended_crops": {
                "primary_crop": rec_crop.title(),
                "display_name": profile.get("display_name", rec_crop.title()),
                "match_level": "Strong Match" if pred["confidence"] >= 0.7 else "Moderate Match",
                "confidence_pct": round(pred["confidence"] * 100, 1),
                "weather_stability": climate_resp.stability_assessment,
                "plain_reasons": plain_reasons,
                "alternatives": [
                    {"crop": t["crop"].title(), "match_pct": round(t["probability"] * 100, 1)}
                    for t in pred["top3"]
                ],
            },
            "latest_crop_prices": mandi_resp["mandis"][:5],
            "price_data_source": mandi_resp["data_source_summary"],
            "nearby_mandi_summary": mandi_resp["selling_decision_support"],
            "fertilizer_recommendations": {
                "npk_plan": fert_resp.npk_recommendation,
                "organic_options": [o.model_dump() for o in fert_resp.organic_fertilizers[:3]],
                "chemical_options": [c.model_dump() for c in fert_resp.chemical_fertilizers[:3]],
                "ph_management": fert_resp.ph_management,
            },
            "nearby_fertilizer_shops": shops_resp["shops"][:3],
            "estimated_cultivation_expenses": {
                "land_area_ha": land_area_ha,
                "land_area_acres": round(land_area_ha * 2.471, 2),
                "seed_inr": est.seed_expenses,
                "fertilizer_inr": est.fertilizer_expenses,
                "labour_inr": est.labour_expenses,
                "irrigation_inr": est.irrigation_expenses,
                "other_inr": est.other_expenses,
                "total_expenses_inr": est.total_expenses,
            },
            "estimated_potential_profit": {
                "estimated_yield_kg": est.total_yield_kg,
                "estimated_revenue_inr": est.total_revenue,
                "estimated_expenses_inr": est.total_expenses,
                "estimated_net_profit_inr": est.net_profit,
                "profit_per_acre_inr": round(est.profit_per_ha / 2.471, 2),
                "break_even_price_per_kg": est.break_even_price_per_kg,
            },
            "disclaimer": (
                "All recommendations, yields, expenses, profits, and market prices are indicative estimates only—not guaranteed. "
                "Please confirm local rates with your nearby mandi and consult your KVK / Agriculture Officer before sowing."
            ),
        }


farmer_advisor_service = FarmerAdvisorService()
