import json
import logging
from typing import Any, Dict, List

from app.core.config import get_settings
from app.schemas.crop import (
    ChemicalFertilizer,
    FertilizerRecommendationInput,
    FertilizerRecommendationResponse,
    NutrientDeficiency,
    OrganicFertilizer,
)

logger = logging.getLogger(__name__)


class FertilizerRecommendationService:
    def __init__(self):
        self.settings = get_settings()
        self.fertilizer_data = self._load_fertilizer_data()

    def _load_fertilizer_data(self) -> Dict[str, Any]:
        try:
            with open(self.settings.FERTILIZER_DATA_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading fertilizer data: {e}")
            return {
                "crop_nutrient_requirements": {},
                "organic_fertilizers": {},
                "chemical_fertilizers": {},
                "ph_management": {},
                "deficiency_symptoms": {},
            }

    def recommend(self, inp: FertilizerRecommendationInput) -> FertilizerRecommendationResponse:
        crop = inp.crop.lower()
        soil_type = inp.soil_type.lower()
        soil_ph = inp.soil_ph

        crop_req = self.fertilizer_data.get("crop_nutrient_requirements", {}).get(crop, {})
        if not crop_req:
            crop_req = self._get_default_requirements()

        organic_fertilizers = self._get_organic_recommendations(crop, soil_type, soil_ph)
        chemical_fertilizers = self._get_chemical_recommendations(
            crop, soil_type, soil_ph, inp.N, inp.P, inp.K, inp.area_ha
        )
        deficiency_analysis = self._analyze_deficiencies(crop, inp.N, inp.P, inp.K, soil_ph)
        npk_recommendation = self._calculate_npk_recommendation(crop_req, inp.N, inp.P, inp.K, inp.area_ha)
        ph_management = self._get_ph_management(soil_ph)

        return FertilizerRecommendationResponse(
            crop=crop.title(),
            soil_type=soil_type.title(),
            soil_ph=soil_ph,
            organic_fertilizers=organic_fertilizers,
            chemical_fertilizers=chemical_fertilizers,
            nutrient_deficiency_analysis=deficiency_analysis,
            npk_recommendation=npk_recommendation,
            ph_management=ph_management,
        )

    def _get_default_requirements(self) -> Dict[str, Any]:
        return {
            "N_kg_per_ha": "100-150",
            "P2O5_kg_per_ha": "50-60",
            "K2O_kg_per_ha": "50-60",
            "ph_range": "6.0-7.0",
            "critical_stages": ["vegetative", "flowering", "grain_filling"],
        }

    def _get_organic_recommendations(self, crop: str, soil_type: str, soil_ph: float) -> List[OrganicFertilizer]:
        organic_data = self.fertilizer_data.get("organic_fertilizers", {})
        recommendations: List[OrganicFertilizer] = []

        for fert_name, fert_info in organic_data.items():
            if fert_name == "biofertilizers":
                for bio_name, bio_info in fert_info.items():
                    suitable = [c.lower() for c in bio_info.get("suitable_crops", [])]
                    if crop in suitable or "all crops" in suitable:
                        recommendations.append(OrganicFertilizer(
                            name=bio_name.replace("_", " ").title(),
                            type="Biofertilizer",
                            application_rate=bio_info.get("application_rate", ""),
                            nutrients={"N": "Biological nitrogen / nutrient mobilization"},
                            benefits=bio_info.get("benefits", []),
                        ))
            else:
                recommendations.append(OrganicFertilizer(
                    name=fert_name.replace("_", " ").title(),
                    type="Organic Manure",
                    application_rate=fert_info.get("application_rate", ""),
                    nutrients=self._parse_nutrients(fert_info.get("nutrient_content", "")),
                    benefits=fert_info.get("benefits", []),
                ))

        return recommendations[:6]

    def _get_chemical_recommendations(
        self, crop: str, soil_type: str, soil_ph: float, N: float, P: float, K: float, area_ha: float
    ) -> List[ChemicalFertilizer]:
        recommendations: List[ChemicalFertilizer] = []
        crop_req = self.fertilizer_data.get("crop_nutrient_requirements", {}).get(crop) or self._get_default_requirements()
        n_req = self._parse_range(crop_req.get("N_kg_per_ha", "100-150"))
        p_req = self._parse_range(crop_req.get("P2O5_kg_per_ha", "50-60"))
        k_req = self._parse_range(crop_req.get("K2O_kg_per_ha", "50-60"))

        n_gap_per_ha = max(10.0, ((n_req[0] + n_req[1]) / 2.0) - N)
        p_gap_per_ha = max(0.0, ((p_req[0] + p_req[1]) / 2.0) - P)
        k_gap_per_ha = max(0.0, ((k_req[0] + k_req[1]) / 2.0) - K)

        urea_kg_total = round((n_gap_per_ha / 0.46) * area_ha, 1)
        urea_bags = round(urea_kg_total / 45.0, 1)
        recommendations.append(ChemicalFertilizer(
            name="Urea (Neem-Coated)",
            npk_ratio="46-0-0",
            application_rate=(
                f"{urea_kg_total} kg total for {area_ha} ha (~{urea_bags} bags of 45 kg; "
                "split: 50% basal, 50% top-dressing)"
            ),
            purpose="Primary nitrogen source for green leafy growth and tillering",
        ))

        dap_kg_total = round((p_gap_per_ha / 0.46) * area_ha, 1)
        dap_bags = round(dap_kg_total / 50.0, 1)
        recommendations.append(ChemicalFertilizer(
            name="DAP (Di-Ammonium Phosphate)",
            npk_ratio="18-46-0",
            application_rate=f"{dap_kg_total} kg total for {area_ha} ha (~{dap_bags} bags of 50 kg at sowing)",
            purpose="Phosphorus for strong root growth and starter nitrogen",
        ))

        mop_kg_total = round((k_gap_per_ha / 0.60) * area_ha, 1)
        mop_bags = round(mop_kg_total / 50.0, 1)
        recommendations.append(ChemicalFertilizer(
            name="Muriate of Potash (MOP)",
            npk_ratio="0-0-60",
            application_rate=f"{mop_kg_total} kg total for {area_ha} ha (~{mop_bags} bags of 50 kg at sowing)",
            purpose="Potassium for grain filling, drought tolerance, and disease resistance",
        ))

        if soil_ph < 5.5:
            recommendations.append(ChemicalFertilizer(
                name="Agricultural Lime / Dolomite",
                npk_ratio="Ca/Mg supplement",
                application_rate="2-5 tonnes/ha (based on local soil test)",
                purpose="Correct soil acidity and unlock phosphorus availability",
            ))
        elif soil_ph > 8.0:
            recommendations.append(ChemicalFertilizer(
                name="Agricultural Gypsum",
                npk_ratio="Ca-S supplement",
                application_rate="2-10 tonnes/ha (for sodic/alkaline soils)",
                purpose="Reclaim alkaline soils, supply calcium and sulphur",
            ))

        for micro in self._check_micronutrients(crop, soil_ph, soil_type):
            recommendations.append(ChemicalFertilizer(
                name=micro["name"],
                npk_ratio=micro["content"],
                application_rate=micro["rate"],
                purpose=micro["purpose"],
            ))

        return recommendations

    def _check_micronutrients(self, crop: str, soil_ph: float, soil_type: str) -> List[Dict[str, str]]:
        micros = []
        if soil_ph > 7.5 or soil_type in ["black", "calcareous"]:
            micros.append({
                "name": "Zinc Sulfate",
                "content": "Zn: 21-33%",
                "rate": "25 kg/ha soil or 0.5% foliar spray",
                "purpose": "Correct Zinc deficiency common in black and high-pH soils",
            })
            micros.append({
                "name": "Ferrous Sulfate",
                "content": "Fe: 19%",
                "rate": "0.5-1% foliar spray",
                "purpose": "Prevent iron yellowing (chlorosis) in calcareous soils",
            })

        if crop in ["cauliflower", "beetroot", "cotton", "sunflower", "groundnut"] or soil_type == "sandy":
            micros.append({
                "name": "Borax",
                "content": "B: 10.5%",
                "rate": "10-15 kg/ha soil or 0.1-0.2% foliar",
                "purpose": "Improve flowering, pollination, and pod/boll setting",
            })
        return micros

    def _analyze_deficiencies(self, crop: str, N: float, P: float, K: float, soil_ph: float) -> List[NutrientDeficiency]:
        crop_req = self.fertilizer_data.get("crop_nutrient_requirements", {}).get(crop) or self._get_default_requirements()
        n_req = self._parse_range(crop_req.get("N_kg_per_ha", "100-150"))
        p_req = self._parse_range(crop_req.get("P2O5_kg_per_ha", "50-60"))
        k_req = self._parse_range(crop_req.get("K2O_kg_per_ha", "50-60"))

        deficiencies: List[NutrientDeficiency] = []

        n_status, n_severity = self._get_status(N, n_req)
        if n_status != "sufficient":
            deficiencies.append(NutrientDeficiency(
                nutrient="Nitrogen (N)",
                status=n_status,
                severity=n_severity,
                symptoms=self.fertilizer_data.get("deficiency_symptoms", {}).get("nitrogen", {}).get("symptoms", []),
            ))

        p_status, p_severity = self._get_status(P, p_req)
        if p_status != "sufficient":
            deficiencies.append(NutrientDeficiency(
                nutrient="Phosphorus (P2O5)",
                status=p_status,
                severity=p_severity,
                symptoms=self.fertilizer_data.get("deficiency_symptoms", {}).get("phosphorus", {}).get("symptoms", []),
            ))

        k_status, k_severity = self._get_status(K, k_req)
        if k_status != "sufficient":
            deficiencies.append(NutrientDeficiency(
                nutrient="Potassium (K2O)",
                status=k_status,
                severity=k_severity,
                symptoms=self.fertilizer_data.get("deficiency_symptoms", {}).get("potassium", {}).get("symptoms", []),
            ))

        if soil_ph < 5.5:
            deficiencies.append(NutrientDeficiency(
                nutrient="Soil pH (Acidic)",
                status="deficient",
                severity="high",
                symptoms=["Poor root growth", "Phosphorus gets locked in soil", "Reduced helpful soil microbes"],
            ))
        elif soil_ph > 8.0:
            deficiencies.append(NutrientDeficiency(
                nutrient="Soil pH (Alkaline)",
                status="deficient",
                severity="high",
                symptoms=["Zinc and Iron yellowing on young leaves", "Hard soil crusting", "Salt stress on roots"],
            ))

        return deficiencies

    def _get_status(self, current: float, required_range: tuple) -> tuple:
        min_req, _ = required_range
        if current >= min_req:
            return "sufficient", "none"
        if current >= min_req * 0.5:
            return "low", "moderate"
        return "deficient", "high"

    def _parse_range(self, range_str: str) -> tuple:
        try:
            parts = range_str.replace("kg/ha", "").strip().split("-")
            return (float(parts[0]), float(parts[1]))
        except Exception:
            return (100.0, 150.0)

    def _parse_nutrients(self, nutrient_str: str) -> Dict[str, str]:
        result = {}
        for part in nutrient_str.split(","):
            if ":" in part:
                k, v = part.split(":", 1)
                result[k.strip()] = v.strip()
        return result

    def _calculate_npk_recommendation(
        self, crop_req: Dict, N: float, P: float, K: float, area_ha: float
    ) -> Dict[str, str]:
        n_req = self._parse_range(crop_req.get("N_kg_per_ha", "100-150"))
        p_req = self._parse_range(crop_req.get("P2O5_kg_per_ha", "50-60"))
        k_req = self._parse_range(crop_req.get("K2O_kg_per_ha", "50-60"))

        n_rec = max(0.0, ((n_req[0] + n_req[1]) / 2.0) - N)
        p_rec = max(0.0, ((p_req[0] + p_req[1]) / 2.0) - P)
        k_rec = max(0.0, ((k_req[0] + k_req[1]) / 2.0) - K)

        urea_ha = round(n_rec / 0.46, 1)
        dap_ha = round(p_rec / 0.46, 1)
        mop_ha = round(k_rec / 0.60, 1)

        return {
            "N_kg_per_ha": f"{round(n_rec, 1)} kg/ha (Urea: {urea_ha} kg/ha | ~{round(urea_ha/2.471, 1)} kg/acre)",
            "P2O5_kg_per_ha": f"{round(p_rec, 1)} kg/ha (DAP: {dap_ha} kg/ha | ~{round(dap_ha/2.471, 1)} kg/acre)",
            "K2O_kg_per_ha": f"{round(k_rec, 1)} kg/ha (MOP: {mop_ha} kg/ha | ~{round(mop_ha/2.471, 1)} kg/acre)",
            "total_for_area_ha": (
                f"N: {round(n_rec * area_ha, 1)} kg, P2O5: {round(p_rec * area_ha, 1)} kg, "
                f"K2O: {round(k_rec * area_ha, 1)} kg (for {area_ha} ha)"
            ),
        }

    def _get_ph_management(self, soil_ph: float) -> str:
        ph_mgmt = self.fertilizer_data.get("ph_management", {})
        if soil_ph < 5.5:
            return ph_mgmt.get("acidic_soils", {}).get("effects", ["Apply agricultural lime based on soil test"])[0]
        if soil_ph > 8.0:
            return ph_mgmt.get("alkaline_soils", {}).get("effects", ["Apply gypsum for alkaline/sodic soils"])[0]
        return "Soil pH is in a healthy range (6.0-7.5). Maintain with compost/FYM and balanced fertilizers."


fertilizer_recommendation_service = FertilizerRecommendationService()
