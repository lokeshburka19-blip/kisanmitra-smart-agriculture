import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
import requests

from app.core.config import get_settings
from app.db.database import db_manager
from app.db.repository import agri_repository
from app.schemas.crop import MarketPriceInput, MarketPriceRecord, MarketPriceResponse

logger = logging.getLogger(__name__)


class MarketPriceService:
    def __init__(self):
        self.settings = get_settings()
        self.api_base_url = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

    def _source_label(self) -> str:
        status = db_manager.get_status()
        if status["backend"] == "mysql":
            return "MySQL Stored Historical Records (sample/manual)"
        return "Local SQLite Fallback (sample/stored - configure MySQL)"

    def _load_db_dataframe(self, inp: MarketPriceInput) -> pd.DataFrame:
        rows = agri_repository.get_historical_prices(
            crop=inp.crop,
            state=inp.state,
            district=inp.district,
            market=inp.market,
            days=max(inp.days, 365),
        )
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["price_date"])
        df["crop"] = df["crop"].astype(str)
        df["data_source"] = self._source_label()
        return df

    def get_current_prices(self, inp: MarketPriceInput) -> MarketPriceResponse:
        live_data = None
        if self.settings.ENABLE_LIVE_MARKET_API and self.settings.DATA_GOV_IN_API_KEY:
            live_data = self._fetch_live_prices(inp)

        combined_df = self._combine_data(live_data, inp)

        if combined_df.empty:
            return MarketPriceResponse(
                current_prices=[],
                historical_data=None,
                price_trend=None,
                source="No stored or live data available for the selected filters",
                observation_date=None,
            )

        latest_date = combined_df["date"].max()
        current_df = combined_df[combined_df["date"] == latest_date]

        current_prices = [
            MarketPriceRecord(
                date=row["date"].strftime("%Y-%m-%d"),
                crop=row["crop"],
                state=row["state"],
                district=row["district"],
                market=row["market"],
                min_price=float(row["min_price"]),
                max_price=float(row["max_price"]),
                modal_price=float(row["modal_price"]),
                unit=row.get("unit", "INR/quintal"),
            )
            for _, row in current_df.iterrows()
        ]

        historical_data = None
        price_trend = None
        if inp.days > 0:
            cutoff_date = latest_date - timedelta(days=inp.days)
            hist_df = combined_df[combined_df["date"] >= cutoff_date].sort_values("date")
            historical_data = [
                MarketPriceRecord(
                    date=row["date"].strftime("%Y-%m-%d"),
                    crop=row["crop"],
                    state=row["state"],
                    district=row["district"],
                    market=row["market"],
                    min_price=float(row["min_price"]),
                    max_price=float(row["max_price"]),
                    modal_price=float(row["modal_price"]),
                    unit=row.get("unit", "INR/quintal"),
                )
                for _, row in hist_df.iterrows()
            ]
            price_trend = self._calculate_trend(hist_df)

        sources = combined_df["data_source"].unique().tolist()
        return MarketPriceResponse(
            current_prices=current_prices,
            historical_data=historical_data,
            price_trend=price_trend,
            source=", ".join(sources),
            observation_date=latest_date.strftime("%Y-%m-%d"),
        )

    def _fetch_live_prices(self, inp: MarketPriceInput) -> Optional[pd.DataFrame]:
        try:
            params: Dict[str, Any] = {
                "api-key": self.settings.DATA_GOV_IN_API_KEY,
                "format": "json",
                "limit": 1000,
            }
            if inp.crop:
                params["filters[commodity]"] = inp.crop
            if inp.state:
                params["filters[state]"] = inp.state
            if inp.district:
                params["filters[district]"] = inp.district
            if inp.market:
                params["filters[market]"] = inp.market

            response = requests.get(self.api_base_url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            if not data.get("records"):
                return None

            records = []
            for record in data["records"]:
                records.append({
                    "date": pd.to_datetime(
                        record.get("arrival_date", record.get("date", datetime.now().strftime("%Y-%m-%d")))
                    ),
                    "crop": record.get("commodity", record.get("crop", "")).lower(),
                    "state": record.get("state", ""),
                    "district": record.get("district", ""),
                    "market": record.get("market", ""),
                    "min_price": float(record.get("min_price", 0)),
                    "max_price": float(record.get("max_price", 0)),
                    "modal_price": float(record.get("modal_price", 0)),
                    "unit": record.get("unit", "INR/quintal"),
                    "data_source": "data.gov.in (Verified Live API)",
                })
            return pd.DataFrame(records)
        except Exception as e:
            logger.warning(f"Failed to fetch live market data: {e}")
            return None

    def _combine_data(self, live_data: Optional[pd.DataFrame], inp: MarketPriceInput) -> pd.DataFrame:
        df = self._load_db_dataframe(inp)

        if live_data is not None and not live_data.empty:
            live_filtered = live_data.copy()
            if inp.crop:
                live_filtered = live_filtered[live_filtered["crop"].str.lower() == inp.crop.lower()]
            if inp.state:
                live_filtered = live_filtered[live_filtered["state"].str.lower() == inp.state.lower()]
            if inp.district:
                live_filtered = live_filtered[live_filtered["district"].str.lower() == inp.district.lower()]
            if inp.market:
                live_filtered = live_filtered[live_filtered["market"].str.lower() == inp.market.lower()]

            if not live_filtered.empty:
                latest_live_date = live_filtered["date"].max()
                latest_db_date = df["date"].max() if not df.empty else None
                if latest_db_date is None or latest_live_date >= latest_db_date:
                    df = df[df["date"] < latest_live_date] if not df.empty else df
                    df = pd.concat([df, live_filtered], ignore_index=True)
                else:
                    df = pd.concat([df, live_filtered], ignore_index=True)

        if df.empty:
            return df
        return df.sort_values("date")

    def _calculate_trend(self, df: pd.DataFrame) -> Dict[str, Any]:
        if df.empty or len(df) < 2:
            return {"trend": "insufficient_data", "change_pct": 0}

        grouped = df.groupby("date")["modal_price"].mean().reset_index().sort_values("date")
        first_price = float(grouped.iloc[0]["modal_price"])
        last_price = float(grouped.iloc[-1]["modal_price"])
        change_pct = ((last_price - first_price) / first_price) * 100 if first_price else 0.0

        if change_pct > 5:
            trend = "increasing"
        elif change_pct < -5:
            trend = "decreasing"
        else:
            trend = "stable"

        return {
            "trend": trend,
            "change_pct": round(change_pct, 2),
            "period_days": int((grouped.iloc[-1]["date"] - grouped.iloc[0]["date"]).days),
            "avg_price": round(float(grouped["modal_price"].mean()), 2),
            "min_price": round(float(grouped["modal_price"].min()), 2),
            "max_price": round(float(grouped["modal_price"].max()), 2),
        }

    def get_price_history(
        self,
        crop: str,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        days: int = 365,
    ) -> List[MarketPriceRecord]:
        rows = agri_repository.get_historical_prices(
            crop=crop,
            state=state,
            district=district,
            market=market,
            days=days,
        )
        return [
            MarketPriceRecord(
                date=str(r["price_date"])[:10],
                crop=r["crop"],
                state=r["state"],
                district=r["district"],
                market=r["market"],
                min_price=float(r["min_price"]),
                max_price=float(r["max_price"]),
                modal_price=float(r["modal_price"]),
                unit=r.get("unit", "INR/quintal"),
            )
            for r in rows
        ]

    def get_five_year_history(
        self,
        crop: str,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
    ) -> Dict[str, Any]:
        history = self.get_price_history(crop, state, district, market, days=1850)
        source_label = self._source_label()

        if not history or len(history) < 10:
            return {
                "crop": crop,
                "state": state or "All States",
                "district": district,
                "market": market,
                "data_sufficient": False,
                "message": "Insufficient historical data for 5-year analysis. Minimum 10 data points required.",
                "data_points": len(history) if history else 0,
                "source": source_label,
            }

        hist_df = pd.DataFrame([
            {"date": pd.to_datetime(r.date), "modal_price": r.modal_price}
            for r in history
        ])
        hist_df["year"] = hist_df["date"].dt.year
        yearly_stats = (
            hist_df.groupby("year")["modal_price"]
            .agg(["mean", "min", "max", "count"])
            .reset_index()
        )

        yearly_data = [
            {
                "year": int(row["year"]),
                "mean": round(float(row["mean"]), 2),
                "min": round(float(row["min"]), 2),
                "max": round(float(row["max"]), 2),
                "count": int(row["count"]),
            }
            for _, row in yearly_stats.iterrows()
        ]

        first_year_avg = yearly_data[0]["mean"]
        last_year_avg = yearly_data[-1]["mean"]
        five_year_change = ((last_year_avg - first_year_avg) / first_year_avg) * 100 if first_year_avg else 0.0

        monthly_series = [
            {
                "date": r.date,
                "modal_price": r.modal_price,
                "market": r.market,
                "state": r.state,
            }
            for r in history
        ]

        return {
            "crop": crop,
            "state": state or "All States",
            "district": district,
            "market": market,
            "data_sufficient": True,
            "period": f"{yearly_data[0]['year']}-{yearly_data[-1]['year']}",
            "yearly_data": yearly_data,
            "monthly_series": monthly_series,
            "five_year_change_pct": round(five_year_change, 2),
            "overall_trend": "increasing" if five_year_change > 5 else "decreasing" if five_year_change < -5 else "stable",
            "total_records": len(hist_df),
            "source": source_label,
        }


market_price_service = MarketPriceService()
