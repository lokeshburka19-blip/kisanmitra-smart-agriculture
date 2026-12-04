from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class FarmerDashboardRequest(BaseModel):
    state: Optional[str] = None
    district: Optional[str] = None
    village_or_pin: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    soil_type: str = Field(default="loamy")
    N: float = Field(default=90, ge=0, le=500)
    P: float = Field(default=42, ge=0, le=500)
    K: float = Field(default=43, ge=0, le=500)
    ph: float = Field(default=6.5, ge=0, le=14)
    temperature: float = Field(default=25.0, ge=-20, le=60)
    humidity: float = Field(default=75.0, ge=0, le=100)
    rainfall: float = Field(default=150.0, ge=0, le=1000)
    land_area_ha: float = Field(default=1.0, gt=0)
    save_history: bool = Field(default=False)


class SoilAnalysisRequest(BaseModel):
    N: float = Field(..., ge=0, le=500)
    P: float = Field(..., ge=0, le=500)
    K: float = Field(..., ge=0, le=500)
    ph: float = Field(..., ge=0, le=14)
    soil_type: str = Field(default="loamy")
    target_crop: Optional[str] = None


class StoredMandiPriceUpdate(BaseModel):
    mandi_id: int = Field(..., ge=1)
    commodity: str = Field(..., min_length=2, max_length=60)
    min_price: float = Field(..., gt=0)
    max_price: float = Field(..., gt=0)
    modal_price: float = Field(..., gt=0)
    observed_at: Optional[str] = None


class PredictionHistoryCreate(BaseModel):
    state: str = ""
    district: str = ""
    village_or_pin: str = ""
    soil_type: str = "loamy"
    N: float
    P: float
    K: float
    ph: float
    temperature: float
    humidity: float
    rainfall: float
    land_area_ha: float = 1.0
    recommended_crop: str
    confidence: float
    reliable: bool = True
    top3: List[Dict[str, Any]] = []
    estimated_cost_inr: Optional[float] = None
    estimated_profit_inr: Optional[float] = None
    notes: str = ""
