import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional
from app.services.crop_model import crop_model_service
from app.schemas.crop import ClimateAnalysisInput, ClimateScenarioResult, ClimateAnalysisResponse
import logging

logger = logging.getLogger(__name__)


class ClimateAnalysisService:
    def __init__(self):
        self.crop_model = crop_model_service

    # Standard climate scenarios based on IPCC projections for India
    SCENARIOS = {
        "current": {"temp_change": 0.0, "rainfall_change_pct": 0.0, "humidity_change": 0.0},
        "rcp26": {"temp_change": 1.0, "rainfall_change_pct": 5.0, "humidity_change": 2.0},
        "rcp45": {"temp_change": 1.8, "rainfall_change_pct": 8.0, "humidity_change": 3.5},
        "rcp60": {"temp_change": 2.2, "rainfall_change_pct": 10.0, "humidity_change": 4.0},
        "rcp85": {"temp_change": 3.7, "rainfall_change_pct": 15.0, "humidity_change": 6.0},
    }

    def analyze(self, inp: ClimateAnalysisInput) -> ClimateAnalysisResponse:
        base_row = {
            "N": inp.N, "P": inp.P, "K": inp.K,
            "temperature": inp.temperature, "humidity": inp.humidity,
            "ph": inp.ph, "rainfall": inp.rainfall
        }

        base_prediction = self.crop_model.predict(base_row)

        scenarios_to_analyze = inp.scenarios if inp.scenarios else list(self.SCENARIOS.keys())
        scenario_results = []

        for scenario_name in scenarios_to_analyze:
            if scenario_name not in self.SCENARIOS:
                continue

            scenario = self.SCENARIOS[scenario_name]
            result = self.crop_model.predict_with_scenario(
                base_row,
                temp_change=scenario["temp_change"],
                rainfall_change_pct=scenario["rainfall_change_pct"],
                humidity_change=scenario["humidity_change"]
            )

            scenario_results.append(ClimateScenarioResult(
                scenario=scenario_name,
                temperature_change=scenario["temp_change"],
                rainfall_change_pct=scenario["rainfall_change_pct"],
                humidity_change=scenario["humidity_change"],
                predicted_crop=result["recommended_crop"],
                confidence=result["confidence"],
                stability_score=result["stability"]
            ))

        vulnerability_score = self._calculate_vulnerability(scenario_results)
        unstable_recommendations = self._identify_unstable(scenario_results)
        stability_assessment = self._assess_stability(vulnerability_score)

        return ClimateAnalysisResponse(
            base_prediction=base_prediction,
            scenarios=scenario_results,
            vulnerability_score=vulnerability_score,
            unstable_recommendations=unstable_recommendations,
            stability_assessment=stability_assessment
        )

    def _calculate_vulnerability(self, scenarios: List[ClimateScenarioResult]) -> float:
        if len(scenarios) < 2:
            return 0.0

        current_crop = next((s.predicted_crop for s in scenarios if s.scenario == "current"), scenarios[0].predicted_crop)
        changes = sum(1 for s in scenarios if s.predicted_crop != current_crop)
        return round(changes / (len(scenarios) - 1), 2)

    def _identify_unstable(self, scenarios: List[ClimateScenarioResult]) -> List[str]:
        unstable = []
        current = next((s for s in scenarios if s.scenario == "current"), None)
        if not current:
            return unstable

        for s in scenarios:
            if s.scenario == "current":
                continue
            if s.predicted_crop != current.predicted_crop:
                unstable.append(f"{current.predicted_crop} -> {s.predicted_crop} under {s.scenario}")
        return unstable

    def _assess_stability(self, vulnerability: float) -> str:
        if vulnerability <= 0.2:
            return "Stable - Crop recommendation remains consistent across climate scenarios"
        elif vulnerability <= 0.5:
            return "Moderate vulnerability - Some climate scenarios change the recommendation"
        else:
            return "High vulnerability - Climate change significantly affects crop suitability"


climate_analysis_service = ClimateAnalysisService()