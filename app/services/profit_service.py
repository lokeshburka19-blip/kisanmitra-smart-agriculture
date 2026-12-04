import logging
from typing import Any, Dict, List

from app.schemas.crop import ProfitEstimationInput, ProfitEstimationResponse, ProfitEstimationResult

logger = logging.getLogger(__name__)

# Indicative average costs in INR per hectare (varies by district, labour availability & irrigation)
DEFAULT_COSTS = {
    "rice": {"seed": 3000, "fertilizer": 8000, "labour": 15000, "irrigation": 5000, "other": 3000},
    "wheat": {"seed": 2500, "fertilizer": 7000, "labour": 12000, "irrigation": 4000, "other": 2500},
    "maize": {"seed": 4000, "fertilizer": 8000, "labour": 10000, "irrigation": 4000, "other": 2000},
    "cotton": {"seed": 6000, "fertilizer": 12000, "labour": 18000, "irrigation": 8000, "other": 4000},
    "chickpea": {"seed": 3500, "fertilizer": 4000, "labour": 8000, "irrigation": 2000, "other": 2000},
    "pigeonpeas": {"seed": 2500, "fertilizer": 4000, "labour": 8000, "irrigation": 2000, "other": 2000},
    "muskmelon": {"seed": 8000, "fertilizer": 10000, "labour": 20000, "irrigation": 8000, "other": 5000},
    "watermelon": {"seed": 6000, "fertilizer": 10000, "labour": 18000, "irrigation": 8000, "other": 4000},
    "groundnut": {"seed": 8000, "fertilizer": 6000, "labour": 12000, "irrigation": 4000, "other": 3000},
    "soybean": {"seed": 4000, "fertilizer": 5000, "labour": 8000, "irrigation": 3000, "other": 2000},
    "mustard": {"seed": 1500, "fertilizer": 5000, "labour": 8000, "irrigation": 3000, "other": 2000},
    "sugarcane": {"seed": 25000, "fertilizer": 20000, "labour": 30000, "irrigation": 15000, "other": 10000},
    "sunflower": {"seed": 3000, "fertilizer": 6000, "labour": 8000, "irrigation": 3000, "other": 2000},
    "sorghum": {"seed": 1500, "fertilizer": 4000, "labour": 8000, "irrigation": 2000, "other": 1500},
    "pearl_millet": {"seed": 1000, "fertilizer": 3000, "labour": 6000, "irrigation": 2000, "other": 1500},
    "lentil": {"seed": 3000, "fertilizer": 4000, "labour": 7000, "irrigation": 2000, "other": 1500},
    "blackgram": {"seed": 2200, "fertilizer": 3500, "labour": 7000, "irrigation": 2000, "other": 1800},
    "mungbean": {"seed": 2000, "fertilizer": 3500, "labour": 6500, "irrigation": 2000, "other": 1500},
    "banana": {"seed": 22000, "fertilizer": 20000, "labour": 30000, "irrigation": 14000, "other": 9000},
    "mango": {"seed": 8000, "fertilizer": 10000, "labour": 15000, "irrigation": 7000, "other": 5000},
    "coconut": {"seed": 7000, "fertilizer": 10000, "labour": 14000, "irrigation": 6000, "other": 5000},
    "jute": {"seed": 2000, "fertilizer": 6000, "labour": 18000, "irrigation": 3000, "other": 3000},
}

DEFAULT_YIELDS = {
    "rice": 4500, "wheat": 4000, "maize": 5000, "cotton": 1600,
    "chickpea": 1250, "pigeonpeas": 1100, "muskmelon": 22000,
    "watermelon": 28000, "groundnut": 2000, "soybean": 1800,
    "mustard": 1500, "sugarcane": 70000, "sunflower": 1300,
    "sorghum": 2100, "pearl_millet": 1600, "lentil": 1100,
    "blackgram": 1000, "mungbean": 950, "banana": 45000,
    "mango": 10000, "coconut": 12000, "jute": 2500,
}

# Indicative selling prices in INR per kg (quintal price / 100)
DEFAULT_PRICES_PER_KG = {
    "rice": 24.5, "wheat": 25.0, "maize": 21.5, "cotton": 65.0,
    "chickpea": 54.0, "pigeonpeas": 70.0, "muskmelon": 16.0,
    "watermelon": 12.5, "groundnut": 58.0, "soybean": 48.0,
    "mustard": 56.5, "sugarcane": 3.65, "sunflower": 52.0,
    "sorghum": 24.5, "pearl_millet": 23.0, "lentil": 61.0,
    "blackgram": 71.0, "mungbean": 75.0, "banana": 19.0,
    "mango": 42.0, "coconut": 31.0, "jute": 49.0,
}


class ProfitEstimationService:
    def estimate(self, inp: ProfitEstimationInput) -> ProfitEstimationResponse:
        crops_to_compare = [inp.crop.lower()]
        if inp.crop.lower() == "compare":
            crops_to_compare = list(DEFAULT_COSTS.keys())

        estimates = [self._calculate_profit(crop, inp) for crop in crops_to_compare]

        best_crop = None
        if len(estimates) > 1:
            best_crop = max(estimates, key=lambda x: x.net_profit).crop

        comparison_table: List[Dict[str, Any]] = []
        for est in estimates:
            comparison_table.append({
                "crop": est.crop,
                "land_area_ha": est.land_area_ha,
                "total_yield_kg": est.total_yield_kg,
                "total_revenue": est.total_revenue,
                "total_expenses": est.total_expenses,
                "net_profit": est.net_profit,
                "profit_per_ha": est.profit_per_ha,
                "profit_margin_pct": est.profit_margin_pct,
                "break_even_price_per_kg": est.break_even_price_per_kg,
            })

        return ProfitEstimationResponse(
            estimates=estimates,
            best_crop=best_crop,
            comparison_table=comparison_table,
        )

    def _calculate_profit(self, crop: str, inp: ProfitEstimationInput) -> ProfitEstimationResult:
        defaults = DEFAULT_COSTS.get(crop, DEFAULT_COSTS["rice"])
        default_yield = DEFAULT_YIELDS.get(crop, 3000)
        default_price = DEFAULT_PRICES_PER_KG.get(crop, 24.0)

        land_area = inp.land_area_ha
        expected_yield = inp.expected_yield_per_ha if inp.expected_yield_per_ha > 0 else default_yield
        market_price = inp.market_price_per_kg if inp.market_price_per_kg > 0 else default_price

        seed_cost = inp.seed_cost_per_ha if inp.seed_cost_per_ha > 0 else defaults["seed"]
        fertilizer_cost = inp.fertilizer_cost_per_ha if inp.fertilizer_cost_per_ha > 0 else defaults["fertilizer"]
        labour_cost = inp.labour_cost_per_ha if inp.labour_cost_per_ha > 0 else defaults["labour"]
        irrigation_cost = inp.irrigation_cost_per_ha if inp.irrigation_cost_per_ha > 0 else defaults["irrigation"]
        other_cost = inp.other_cost_per_ha if inp.other_cost_per_ha > 0 else defaults["other"]

        total_yield = expected_yield * land_area
        total_revenue = total_yield * market_price

        seed_expenses = seed_cost * land_area
        fertilizer_expenses = fertilizer_cost * land_area
        labour_expenses = labour_cost * land_area
        irrigation_expenses = irrigation_cost * land_area
        other_expenses = other_cost * land_area

        total_expenses = seed_expenses + fertilizer_expenses + labour_expenses + irrigation_expenses + other_expenses
        net_profit = total_revenue - total_expenses
        profit_per_ha = net_profit / land_area if land_area > 0 else 0
        profit_margin_pct = (net_profit / total_revenue * 100) if total_revenue > 0 else 0
        break_even_price = total_expenses / total_yield if total_yield > 0 else 0

        return ProfitEstimationResult(
            crop=crop.title(),
            land_area_ha=land_area,
            total_yield_kg=round(total_yield, 2),
            total_revenue=round(total_revenue, 2),
            seed_expenses=round(seed_expenses, 2),
            fertilizer_expenses=round(fertilizer_expenses, 2),
            labour_expenses=round(labour_expenses, 2),
            irrigation_expenses=round(irrigation_expenses, 2),
            other_expenses=round(other_expenses, 2),
            total_expenses=round(total_expenses, 2),
            net_profit=round(net_profit, 2),
            profit_per_ha=round(profit_per_ha, 2),
            profit_margin_pct=round(profit_margin_pct, 2),
            break_even_price_per_kg=round(break_even_price, 2),
        )


profit_estimation_service = ProfitEstimationService()
