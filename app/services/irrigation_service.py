import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from app.core.config import get_settings
from app.schemas.crop import (
    IrrigationRecommendationInput, IrrigationRecommendationResponse,
    IrrigationSchedule
)
import logging

logger = logging.getLogger(__name__)


class IrrigationRecommendationService:
    def __init__(self):
        self.settings = get_settings()
        self.irrigation_data = self._load_irrigation_data()

    def _load_irrigation_data(self) -> Dict[str, Any]:
        try:
            with open(self.settings.IRRIGATION_DATA_PATH, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading irrigation data: {e}")
            return {"crop_water_requirements": {}, "soil_type_adjustments": {}, "irrigation_methods": {}}

    def recommend(self, inp: IrrigationRecommendationInput) -> IrrigationRecommendationResponse:
        crop = inp.crop.lower()
        soil_type = inp.soil_type.lower()

        crop_req = self.irrigation_data.get("crop_water_requirements", {}).get(crop, {})
        if not crop_req:
            crop_req = self._get_default_requirements()

        soil_adj = self.irrigation_data.get("soil_type_adjustments", {}).get(soil_type, {})
        if not soil_adj:
            soil_adj = self.irrigation_data.get("soil_type_adjustments", {}).get("loamy", {})

        growth_stage = inp.growth_stage.lower()
        stage_coeff = crop_req.get("growth_stage_coefficients", {}).get(growth_stage, 1.0)

        base_daily_mm = self._parse_peak_daily(crop_req.get("peak_daily_mm", "5-7"))
        adjusted_daily_mm = (base_daily_mm[0] + base_daily_mm[1]) / 2 * stage_coeff
        adjusted_daily_mm *= soil_adj.get("amount_multiplier", 1.0)

        frequency_multiplier = soil_adj.get("frequency_multiplier", 1.0)
        base_frequency_days = 2
        adjusted_frequency = max(1, round(base_frequency_days * frequency_multiplier))

        preferred_method = inp.irrigation_method
        if not preferred_method:
            preferred_method = soil_adj.get("recommended_methods", ["drip"])[0]

        recommended_schedule = self._create_schedule(
            preferred_method, adjusted_daily_mm, adjusted_frequency, growth_stage, crop
        )

        alternative_methods = []
        for method in soil_adj.get("recommended_methods", ["drip", "sprinkler"]):
            if method != preferred_method:
                alt_schedule = self._create_schedule(
                    method, adjusted_daily_mm, adjusted_frequency, growth_stage, crop
                )
                alternative_methods.append(alt_schedule)

        water_conservation = self._get_conservation_tips(crop, soil_type, growth_stage)
        critical_periods = self.irrigation_data.get("critical_irrigation_stages_by_crop", {}).get(crop, [])

        return IrrigationRecommendationResponse(
            crop=crop.title(),
            soil_type=soil_type.title(),
            growth_stage=growth_stage.title(),
            current_conditions={
                "temperature": inp.temperature,
                "humidity": inp.humidity,
                "rainfall": inp.rainfall
            },
            recommended_method=preferred_method.title(),
            irrigation_schedule=recommended_schedule,
            alternative_methods=alternative_methods,
            water_conservation_tips=water_conservation,
            critical_periods=critical_periods
        )

    def _get_default_requirements(self) -> Dict[str, Any]:
        return {
            "total_water_mm": "500-800",
            "peak_daily_mm": "5-7",
            "critical_stages": ["vegetative", "flowering", "grain_filling"],
            "growth_stage_coefficients": {
                "germination": 0.7, "vegetative": 0.9,
                "flowering": 1.1, "grain_filling": 1.0, "maturity": 0.5
            }
        }

    def _parse_peak_daily(self, peak_str: str) -> tuple:
        try:
            parts = peak_str.replace("mm", "").strip().split("-")
            return (float(parts[0]), float(parts[1]))
        except:
            return (5, 7)

    def _create_schedule(self, method: str, daily_mm: float, frequency_days: int,
                         growth_stage: str, crop: str) -> IrrigationSchedule:
        method_info = self.irrigation_data.get("irrigation_methods", {}).get(method, {})

        if method == "drip":
            duration = "1-2 hours"
            water_amount = daily_mm * frequency_days
            timing = "Early morning (6-8 AM) or evening (6-8 PM)"
        elif method == "sprinkler":
            duration = "2-4 hours"
            water_amount = daily_mm * frequency_days / 0.8
            timing = "Early morning (6-8 AM) to minimize evaporation"
        elif method == "surface":
            duration = "4-8 hours"
            water_amount = daily_mm * frequency_days / 0.5
            timing = "Daytime for monitoring"
        else:
            duration = "2-3 hours"
            water_amount = daily_mm * frequency_days
            timing = "Early morning"

        return IrrigationSchedule(
            method=method.title(),
            frequency=f"Every {frequency_days} day(s)",
            duration_per_session=duration,
            water_amount_mm=round(water_amount, 1),
            timing=timing
        )

    def _get_conservation_tips(self, crop: str, soil_type: str, growth_stage: str) -> List[str]:
        tips = [
            "Use mulching to reduce evaporation losses by 20-40%",
            "Schedule irrigation during early morning or late evening",
            "Adopt deficit irrigation during non-critical growth stages",
            "Use soil moisture sensors for precision scheduling",
            "Practice laser land leveling for uniform water distribution"
        ]

        conservation_practices = self.irrigation_data.get("water_conservation_practices", [])
        for practice in conservation_practices:
            if crop in practice.get("suitable_crops", "").lower() or "all" in practice.get("suitable_crops", "").lower():
                tips.append(f"{practice['practice']}: {practice['description']} (saves {practice['water_saving']})")

        return tips[:8]


irrigation_recommendation_service = IrrigationRecommendationService()