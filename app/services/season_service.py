import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
from app.core.config import get_settings
from app.schemas.crop import SeasonRecommendationInput, SeasonRecommendationResponse, CropSeasonInfo
import logging

logger = logging.getLogger(__name__)


class SeasonRecommendationService:
    def __init__(self):
        self.settings = get_settings()
        self.season_data = self._load_season_data()

    def _load_season_data(self) -> Dict[str, Any]:
        try:
            with open(self.settings.SEASON_DATA_PATH, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading season data: {e}")
            return {"seasons": {}, "crop_details": {}, "state_season_mapping": {}}

    def get_current_season(self) -> str:
        month = datetime.now().month
        if 6 <= month <= 10:
            return "kharif"
        elif 11 <= month <= 3:
            return "rabi"
        else:
            return "zaid"

    def get_season_for_month(self, month: int) -> str:
        if 6 <= month <= 10:
            return "kharif"
        elif 11 <= month <= 3:
            return "rabi"
        else:
            return "zaid"

    def recommend(self, inp: SeasonRecommendationInput) -> SeasonRecommendationResponse:
        current_season = inp.season if inp.season else self.get_current_season()
        state = inp.state.title()

        if state not in self.season_data.get("state_season_mapping", {}):
            logger.warning(f"State {state} not found in mapping, using default seasons")
            available_seasons = ["kharif", "rabi", "zaid"]
        else:
            available_seasons = self.season_data["state_season_mapping"][state]

        if current_season not in available_seasons:
            current_season = available_seasons[0]

        if inp.crop:
            crops_to_check = [inp.crop.lower()]
        else:
            crops_to_check = self.season_data.get("seasons", {}).get(current_season, {}).get("crops", [])

        recommended_crops = []
        crop_details = self.season_data.get("crop_details", {})

        for crop_name in crops_to_check:
            if crop_name in crop_details:
                detail = crop_details[crop_name]
                if inp.season is None or current_season in detail.get("seasons", []):
                    suitable_states = detail.get("suitable_states", [])
                    if not inp.state or state in suitable_states:
                        recommended_crops.append(CropSeasonInfo(
                            crop=crop_name.title(),
                            season=current_season.title(),
                            sowing_period=detail.get("sowing", ""),
                            harvesting_period=detail.get("harvesting", ""),
                            suitable_states=suitable_states,
                            temperature_range=detail.get("temperature_range", ""),
                            rainfall_requirement=detail.get("rainfall_requirement", ""),
                            weather_suitability=detail.get("weather_suitability", {})
                        ))

        return SeasonRecommendationResponse(
            current_season=current_season.title(),
            recommended_crops=recommended_crops,
            state=state,
            district=inp.district
        )

    def get_all_seasons_for_state(self, state: str) -> Dict[str, Any]:
        state = state.title()
        available_seasons = self.season_data.get("state_season_mapping", {}).get(state, ["kharif", "rabi", "zaid"])
        result = {}
        for season in available_seasons:
            season_info = self.season_data.get("seasons", {}).get(season, {})
            result[season] = {
                "months": season_info.get("months", ""),
                "description": season_info.get("description", ""),
                "crops": season_info.get("crops", [])
            }
        return result

    def get_crop_calendar(self, crop: str) -> Optional[Dict[str, Any]]:
        crop = crop.lower()
        crop_details = self.season_data.get("crop_details", {})
        if crop in crop_details:
            return crop_details[crop]
        return None


season_recommendation_service = SeasonRecommendationService()