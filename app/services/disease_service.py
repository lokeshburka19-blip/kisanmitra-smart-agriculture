import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from app.core.config import get_settings
from app.schemas.crop import (
    DiseasePreventionInput, DiseasePreventionResponse,
    DiseaseInfo, PestInfo, PreventionMeasure
)
import logging

logger = logging.getLogger(__name__)


class DiseasePreventionService:
    def __init__(self):
        self.settings = get_settings()
        self.disease_data = self._load_disease_data()

    def _load_disease_data(self) -> Dict[str, Any]:
        try:
            with open(self.settings.DISEASE_DATA_PATH, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading disease data: {e}")
            return {"crop_diseases": {}, "ipm_principles": [], "biopesticides": {}}

    def recommend(self, inp: DiseasePreventionInput) -> DiseasePreventionResponse:
        crop = inp.crop.lower()
        temp = inp.temperature
        humidity = inp.humidity
        rainfall = inp.rainfall
        growth_stage = inp.growth_stage.lower()
        season = inp.season.lower()

        crop_diseases = self.disease_data.get("crop_diseases", {}).get(crop, {})
        diseases = crop_diseases.get("diseases", [])
        pests = crop_diseases.get("pests", [])

        disease_infos = []
        for d in diseases:
            risk = self._assess_disease_risk(d, temp, humidity, rainfall, growth_stage, season)
            disease_infos.append(DiseaseInfo(
                name=d["name"],
                type=d["type"],
                causal_agent=d["causal_agent"],
                symptoms=d["symptoms"],
                favorable_conditions=d["favorable_conditions"],
                risk_level=risk
            ))

        pest_infos = []
        for p in pests:
            risk = self._assess_pest_risk(p, temp, humidity, rainfall, growth_stage, season)
            pest_infos.append(PestInfo(
                name=p["name"],
                type=p["type"],
                symptoms=p["symptoms"],
                favorable_conditions=p["favorable_conditions"],
                risk_level=risk
            ))

        env_risk = self._assess_environmental_risk(temp, humidity, rainfall, crop)
        preventive_measures = self._get_preventive_measures(crop, disease_infos, pest_infos, growth_stage, season)
        ipm_recommendations = self._get_ipm_recommendations(crop)
        monitoring_schedule = self._get_monitoring_schedule(crop, growth_stage)

        return DiseasePreventionResponse(
            crop=crop.title(),
            current_conditions={
                "temperature": temp,
                "humidity": humidity,
                "rainfall": rainfall,
                "growth_stage": growth_stage,
                "season": season
            },
            diseases=disease_infos,
            pests=pest_infos,
            environmental_risk_assessment=env_risk,
            preventive_measures=preventive_measures,
            ipm_recommendations=ipm_recommendations,
            monitoring_schedule=monitoring_schedule,
            disclaimer="This is a risk assessment tool for preventive planning. It does not constitute a confirmed disease diagnosis. Consult agricultural extension officers or plant pathologists for confirmed diagnosis and treatment."
        )

    def _assess_disease_risk(self, disease: Dict, temp: float, humidity: float,
                             rainfall: float, growth_stage: str, season: str) -> str:
        conditions = disease.get("favorable_conditions", {})
        risk_factors = 0

        temp_range = conditions.get("temperature", "")
        if temp_range:
            try:
                if "-" in temp_range:
                    t_min, t_max = map(float, temp_range.replace("°C", "").split("-"))
                    if t_min <= temp <= t_max:
                        risk_factors += 1
            except:
                pass

        hum_str = conditions.get("humidity", "")
        if hum_str:
            try:
                if ">" in hum_str:
                    h_min = float(hum_str.replace(">", "").replace("%", ""))
                    if humidity >= h_min:
                        risk_factors += 1
                elif "-" in hum_str:
                    h_min, h_max = map(float, hum_str.replace("%", "").split("-"))
                    if h_min <= humidity <= h_max:
                        risk_factors += 1
            except:
                pass

        rain_str = conditions.get("rainfall", "")
        if rain_str and "high" in rain_str.lower():
            if rainfall > 50:
                risk_factors += 1

        base_risk = disease.get("risk_level", "Moderate")
        if risk_factors >= 3:
            return "Very High"
        elif risk_factors >= 2:
            return "High"
        elif risk_factors >= 1:
            return "Moderate"
        else:
            return "Low"

    def _assess_pest_risk(self, pest: Dict, temp: float, humidity: float,
                          rainfall: float, growth_stage: str, season: str) -> str:
        conditions = pest.get("favorable_conditions", {})
        risk_factors = 0

        temp_range = conditions.get("temperature", "")
        if temp_range:
            try:
                if "-" in temp_range:
                    t_min, t_max = map(float, temp_range.replace("°C", "").split("-"))
                    if t_min <= temp <= t_max:
                        risk_factors += 1
            except:
                pass

        hum_str = conditions.get("humidity", "")
        if hum_str:
            try:
                if ">" in hum_str:
                    h_min = float(hum_str.replace(">", "").replace("%", ""))
                    if humidity >= h_min:
                        risk_factors += 1
                elif "moderate" in hum_str.lower():
                    if 40 <= humidity <= 80:
                        risk_factors += 1
                elif "low" in hum_str.lower():
                    if humidity < 60:
                        risk_factors += 1
            except:
                pass

        base_risk = pest.get("risk_level", "Moderate")
        if risk_factors >= 2:
            return "Very High"
        elif risk_factors >= 1:
            return "High"
        else:
            return "Moderate"

    def _assess_environmental_risk(self, temp: float, humidity: float,
                                   rainfall: float, crop: str) -> Dict[str, str]:
        risks = {}

        if temp > 35:
            risks["temperature"] = "High temperature stress - increases pest metabolism, disease spread"
        elif temp < 10:
            risks["temperature"] = "Low temperature stress - slows growth, favors some fungi"
        else:
            risks["temperature"] = "Optimal temperature range for most crops"

        if humidity > 85:
            risks["humidity"] = "Very high humidity - favors fungal/bacterial diseases"
        elif humidity > 70:
            risks["humidity"] = "High humidity - moderate disease risk"
        elif humidity < 40:
            risks["humidity"] = "Low humidity - favors mites, thrips, spider mites"
        else:
            risks["humidity"] = "Moderate humidity - generally favorable"

        if rainfall > 100:
            risks["rainfall"] = "Heavy rainfall - waterlogging risk, disease spread, nutrient leaching"
        elif rainfall > 50:
            risks["rainfall"] = "Moderate rainfall - good for crops, monitor drainage"
        elif rainfall > 10:
            risks["rainfall"] = "Light rainfall - beneficial, minimal disease risk"
        else:
            risks["rainfall"] = "Low/no rainfall - irrigation needed, drought stress risk"

        return risks

    def _get_preventive_measures(self, crop: str, diseases: List[DiseaseInfo],
                                 pests: List[PestInfo], growth_stage: str, season: str) -> List[PreventionMeasure]:
        measures = []

        high_risk_diseases = [d for d in diseases if d.risk_level in ["High", "Very High"]]
        high_risk_pests = [p for p in pests if p.risk_level in ["High", "Very High"]]

        for d in high_risk_diseases:
            measures.append(PreventionMeasure(
                measure=f"Preventive spray for {d.name}",
                type="Cultural/Chemical",
                description=f"Apply recommended fungicide/bactericide before onset. {d.type} disease favored by current conditions.",
                timing=f"At {growth_stage} stage, repeat at 10-15 day intervals if conditions persist"
            ))

        for p in high_risk_pests:
            measures.append(PreventionMeasure(
                measure=f"Monitoring and control for {p.name}",
                type="Integrated Pest Management",
                description=f"Install pheromone traps, scout fields regularly. {p.type} pest activity expected.",
                timing=f"Weekly monitoring during {growth_stage} stage"
            ))

        measures.extend([
            PreventionMeasure(
                measure="Seed treatment",
                type="Cultural",
                description="Treat seeds with fungicide + biofertilizer (Trichoderma/Pseudomonas) before sowing",
                timing="Pre-sowing"
            ),
            PreventionMeasure(
                measure="Field sanitation",
                type="Cultural",
                description="Remove crop residues, weeds, and infected plant debris",
                timing="Post-harvest and pre-sowing"
            ),
            PreventionMeasure(
                measure="Crop rotation",
                type="Cultural",
                description="Rotate with non-host crops to break pest/disease cycles",
                timing="Seasonal planning"
            ),
            PreventionMeasure(
                measure="Resistant varieties",
                type="Genetic",
                description="Use disease/pest resistant/tolerant varieties recommended for the region",
                timing="Variety selection"
            ),
            PreventionMeasure(
                measure="Balanced nutrition",
                type="Nutritional",
                description="Avoid excess nitrogen; ensure adequate K and micronutrients for disease resistance",
                timing="Throughout crop cycle"
            ),
            PreventionMeasure(
                measure="Water management",
                type="Cultural",
                description="Avoid waterlogging; use drip irrigation to reduce leaf wetness",
                timing="Throughout crop cycle"
            )
        ])

        return measures

    def _get_ipm_recommendations(self, crop: str) -> List[str]:
        ipm = self.disease_data.get("ipm_principles", [])
        biopesticides = self.disease_data.get("biopesticides", {})

        recommendations = ipm[:5]

        crop_biopesticides = []
        for bp_name, bp_info in biopesticides.items():
            crops = bp_info.get("crops", "").lower()
            if crop in crops or "all" in crops:
                crop_biopesticides.append(f"{bp_name.replace('_', ' ').title()}: {bp_info['target']} - {bp_info['application']}")

        if crop_biopesticides:
            recommendations.append("Recommended biopesticides: " + "; ".join(crop_biopesticides[:3]))

        return recommendations

    def _get_monitoring_schedule(self, crop: str, growth_stage: str) -> List[str]:
        base_schedule = [
            "Weekly field scouting for pest/disease symptoms",
            "Install yellow/blue sticky traps for flying insects",
            "Use pheromone traps for major lepidopteran pests",
            "Monitor weather forecast for disease-favorable conditions",
            "Check soil moisture and crop water status regularly"
        ]

        stage_specific = {
            "germination": [
                "Daily check for seedling emergence and damping-off",
                "Monitor for cutworm and soil pests"
            ],
            "vegetative": [
                "Weekly leaf inspection for foliar diseases",
                "Check for stem borers and defoliators",
                "Monitor nutrient deficiency symptoms"
            ],
            "flowering": [
                "Daily monitoring for pollinator activity",
                "Intensive scouting for flower/fruit pests",
                "Watch for blast, blight, rust during flowering"
            ],
            "fruiting": [
                "Monitor fruit/pod development for borers",
                "Check for fruit rot and post-harvest diseases",
                "Assess maturity for harvest timing"
            ],
            "maturity": [
                "Pre-harvest interval check for pesticide residues",
                "Monitor for storage pest entry points",
                "Plan harvest during dry weather"
            ]
        }

        return base_schedule + stage_specific.get(growth_stage, [])


disease_prevention_service = DiseasePreventionService()