import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.db.database import db_manager
from app.db.repository import agri_repository
from app.schemas.farmer import (
    FarmerDashboardRequest,
    PredictionHistoryCreate,
    SoilAnalysisRequest,
    StoredMandiPriceUpdate,
)
from app.services.farmer_advisor_service import farmer_advisor_service
from app.services.location_service import location_service
from app.services.mandi_service import nearby_mandi_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/system/status")
async def system_status():
    return {
        "database": db_manager.get_status(),
        "live_market_api_enabled": nearby_mandi_service.settings.ENABLE_LIVE_MARKET_API,
        "auth_required": False,
    }


@router.get("/locations/states")
async def get_states():
    return {"states": location_service.list_states()}


@router.get("/locations/districts")
async def get_districts(state: Optional[str] = None):
    return {"state": state, "districts": location_service.list_districts(state=state)}


@router.get("/locations/resolve")
async def resolve_location(
    state: Optional[str] = None,
    district: Optional[str] = None,
    village_or_pin: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
):
    return location_service.resolve(
        state=state,
        district=district,
        village_or_pin=village_or_pin,
        latitude=latitude,
        longitude=longitude,
    )


@router.post("/farmer/dashboard")
async def farmer_dashboard(inp: FarmerDashboardRequest):
    try:
        return farmer_advisor_service.get_dashboard_overview(**inp.model_dump())
    except Exception as exc:
        logger.error(f"Dashboard overview error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/crops/list")
async def list_crops():
    return {"crops": farmer_advisor_service.list_supported_crops()}


@router.get("/crops/info/{crop}")
async def get_crop_info(
    crop: str,
    state: str = "Andhra Pradesh",
    soil_type: str = "loamy",
    N: float = 70,
    P: float = 40,
    K: float = 40,
    ph: float = 6.5,
    area_ha: float = 1.0,
):
    try:
        return farmer_advisor_service.get_crop_information(
            crop=crop, state=state, soil_type=soil_type, N=N, P=P, K=K, ph=ph, area_ha=area_ha
        )
    except Exception as exc:
        logger.error(f"Crop info error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/soil/analyze")
async def analyze_soil(inp: SoilAnalysisRequest):
    try:
        return farmer_advisor_service.analyze_soil(**inp.model_dump())
    except Exception as exc:
        logger.error(f"Soil analysis error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/shops/nearby")
async def nearby_fertilizer_shops(
    state: Optional[str] = None,
    district: Optional[str] = None,
    village_or_pin: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    organic_only: bool = False,
    fertilizer_query: Optional[str] = None,
    only_selected_state: bool = False,
):
    try:
        return farmer_advisor_service.find_nearby_fertilizer_shops(
            state=state,
            district=district,
            village_or_pin=village_or_pin,
            latitude=latitude,
            longitude=longitude,
            organic_only=organic_only,
            fertilizer_query=fertilizer_query,
            only_selected_state=only_selected_state,
        )
    except Exception as exc:
        logger.error(f"Nearby fertilizer shops error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/mandis/nearby")
async def nearby_mandis(
    commodity: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    village_or_pin: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    max_distance_km: Optional[float] = Query(default=None, gt=0),
    sort_by: str = Query(default="distance", description="distance | modal_price | updated | net_amount"),
    quantity_quintals: float = Query(default=10.0, gt=0),
    transport_cost_per_km: float = Query(default=0.0, ge=0),
    flat_transport_cost: Optional[float] = Query(default=None, ge=0),
    only_selected_state: bool = False,
):
    try:
        return nearby_mandi_service.find_nearby_mandis(
            commodity=commodity,
            state=state,
            district=district,
            village_or_pin=village_or_pin,
            latitude=latitude,
            longitude=longitude,
            max_distance_km=max_distance_km,
            sort_by=sort_by,
            quantity_quintals=quantity_quintals,
            transport_cost_per_km=transport_cost_per_km,
            flat_transport_cost=flat_transport_cost,
            only_selected_state=only_selected_state,
        )
    except Exception as exc:
        logger.error(f"Nearby mandi error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/mandis/price-entry")
async def update_stored_mandi_price(inp: StoredMandiPriceUpdate):
    """Manually update/maintain a mandi price record in MySQL (labeled as stored, not live)."""
    try:
        row_id = agri_repository.update_stored_mandi_price(
            mandi_id=inp.mandi_id,
            commodity=inp.commodity,
            min_price=inp.min_price,
            max_price=inp.max_price,
            modal_price=inp.modal_price,
            observed_at=inp.observed_at,
            data_source="mysql_manual_entry",
            is_live=0,
        )
        return {"status": "saved", "record_id": row_id, "data_source": "Latest Stored Price (Manual Entry)"}
    except Exception as exc:
        logger.error(f"Mandi price update error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/history")
async def list_prediction_history(limit: int = Query(default=50, ge=1, le=200)):
    return {"records": agri_repository.list_prediction_history(limit=limit)}


@router.post("/history")
async def save_prediction_history(inp: PredictionHistoryCreate):
    rec_id = agri_repository.save_prediction_history(inp.model_dump())
    return {"status": "saved", "id": rec_id}


@router.delete("/history/{record_id}")
async def delete_prediction_history(record_id: int):
    agri_repository.delete_prediction_history(record_id)
    return {"status": "deleted", "id": record_id}
