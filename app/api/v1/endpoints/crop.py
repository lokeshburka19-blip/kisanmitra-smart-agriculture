from fastapi import APIRouter, HTTPException
from app.schemas.crop import (
    CropInput, CropPredictionResponse,
    ClimateAnalysisInput, ClimateAnalysisResponse,
    SeasonRecommendationInput, SeasonRecommendationResponse,
    FertilizerRecommendationInput, FertilizerRecommendationResponse,
    ProfitEstimationInput, ProfitEstimationResponse,
    MarketPriceInput, MarketPriceResponse,
    MarketForecastInput, MarketForecastResponse,
    IrrigationRecommendationInput, IrrigationRecommendationResponse,
    DiseasePreventionInput, DiseasePreventionResponse,
    FiveYearHistoryResponse
)
from app.services.crop_model import crop_model_service
from app.services.climate_service import climate_analysis_service
from app.services.season_service import season_recommendation_service
from app.services.fertilizer_service import fertilizer_recommendation_service
from app.services.profit_service import profit_estimation_service
from app.services.market_service import market_price_service
from app.services.market_forecast_service import market_forecast_service
from app.services.irrigation_service import irrigation_recommendation_service
from app.services.disease_service import disease_prevention_service
from app.db.repository import agri_repository
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/")
async def root():
    return {
        "status": "ok",
        "service": "Smart Agriculture Decision Support System",
        "version": "1.0.0"
    }


@router.get("/model-info")
async def model_info():
    return crop_model_service.get_model_info()


@router.post("/predict", response_model=CropPredictionResponse)
async def predict_crop(
    inp: CropInput,
    save_history: bool = False,
    state: str = "",
    district: str = "",
    village_or_pin: str = "",
    soil_type: str = "loamy",
    land_area_ha: float = 1.0,
):
    try:
        data = inp.model_dump()
        result = crop_model_service.predict(data)
        if save_history:
            agri_repository.save_prediction_history({
                **data,
                "state": state,
                "district": district,
                "village_or_pin": village_or_pin,
                "soil_type": soil_type,
                "land_area_ha": land_area_ha,
                "recommended_crop": result["recommended_crop"],
                "confidence": result["confidence"],
                "reliable": result["reliable"],
                "top3": result["top3"],
                "notes": "Saved from Crop Recommendation",
            })
        return result
    except Exception as e:
        logger.error(f"Prediction error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/climate/analyze", response_model=ClimateAnalysisResponse)
async def analyze_climate(inp: ClimateAnalysisInput):
    try:
        result = climate_analysis_service.analyze(inp)
        return result
    except Exception as e:
        logger.error(f"Climate analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/season/recommend", response_model=SeasonRecommendationResponse)
async def recommend_season(inp: SeasonRecommendationInput):
    try:
        result = season_recommendation_service.recommend(inp)
        return result
    except Exception as e:
        logger.error(f"Season recommendation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/fertilizer/recommend", response_model=FertilizerRecommendationResponse)
async def recommend_fertilizer(inp: FertilizerRecommendationInput):
    try:
        result = fertilizer_recommendation_service.recommend(inp)
        return result
    except Exception as e:
        logger.error(f"Fertilizer recommendation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/profit/estimate", response_model=ProfitEstimationResponse)
async def estimate_profit(inp: ProfitEstimationInput):
    try:
        result = profit_estimation_service.estimate(inp)
        return result
    except Exception as e:
        logger.error(f"Profit estimation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/market/current", response_model=MarketPriceResponse)
async def get_current_market_prices(
    crop: str = None,
    state: str = None,
    district: str = None,
    market: str = None,
    days: int = 30
):
    inp = MarketPriceInput(
        crop=crop, state=state, district=district,
        market=market, days=days
    )
    try:
        result = market_price_service.get_current_prices(inp)
        return result
    except Exception as e:
        logger.error(f"Market price error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/market/history", response_model=MarketPriceResponse)
async def get_market_history(
    crop: str,
    state: str,
    district: str = None,
    market: str = None,
    days: int = 365
):
    inp = MarketPriceInput(
        crop=crop, state=state, district=district,
        market=market, days=days
    )
    try:
        result = market_price_service.get_current_prices(inp)
        return result
    except Exception as e:
        logger.error(f"Market history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/market/history/5year", response_model=FiveYearHistoryResponse)
async def get_five_year_history(
    crop: str,
    state: str,
    district: str = None,
    market: str = None
):
    try:
        result = market_price_service.get_five_year_history(crop, state, district, market)
        return result
    except Exception as e:
        logger.error(f"Five-year history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/market/forecast", response_model=MarketForecastResponse)
async def forecast_market_prices(inp: MarketForecastInput):
    try:
        result = market_forecast_service.forecast(inp)
        return result
    except Exception as e:
        logger.error(f"Market forecast error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/irrigation/recommend", response_model=IrrigationRecommendationResponse)
async def recommend_irrigation(inp: IrrigationRecommendationInput):
    try:
        result = irrigation_recommendation_service.recommend(inp)
        return result
    except Exception as e:
        logger.error(f"Irrigation recommendation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/disease/prevention", response_model=DiseasePreventionResponse)
async def prevent_disease(inp: DiseasePreventionInput):
    try:
        result = disease_prevention_service.recommend(inp)
        return result
    except Exception as e:
        logger.error(f"Disease prevention error: {e}")
        raise HTTPException(status_code=500, detail=str(e))