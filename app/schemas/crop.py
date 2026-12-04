from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


class CropInput(BaseModel):
    N: float = Field(..., ge=0, le=500, description="Nitrogen content in soil (kg/ha)", examples=[90])
    P: float = Field(..., ge=0, le=500, description="Phosphorus content in soil (kg/ha)", examples=[42])
    K: float = Field(..., ge=0, le=500, description="Potassium content in soil (kg/ha)", examples=[43])
    temperature: float = Field(..., ge=-20, le=60, description="Temperature in Celsius", examples=[20.9])
    humidity: float = Field(..., ge=0, le=100, description="Relative humidity percentage", examples=[82])
    ph: float = Field(..., ge=0, le=14, description="Soil pH", examples=[6.5])
    rainfall: float = Field(..., ge=0, le=1000, description="Rainfall in mm", examples=[202.9])

    @field_validator('N', 'P', 'K', 'temperature', 'humidity', 'ph', 'rainfall', mode='before')
    @classmethod
    def convert_to_float(cls, v):
        if isinstance(v, str):
            return float(v)
        return v


class TopCropPrediction(BaseModel):
    crop: str
    probability: float


class CropPredictionResponse(BaseModel):
    recommended_crop: str
    confidence: float
    stability: float
    reliable: bool
    warnings: List[str]
    top3: List[TopCropPrediction]
    feature_importance: Optional[Dict[str, float]] = None


class ClimateAnalysisInput(BaseModel):
    N: float = Field(..., ge=0, le=500)
    P: float = Field(..., ge=0, le=500)
    K: float = Field(..., ge=0, le=500)
    temperature: float = Field(..., ge=-20, le=60)
    humidity: float = Field(..., ge=0, le=100)
    ph: float = Field(..., ge=0, le=14)
    rainfall: float = Field(..., ge=0, le=1000)
    temp_variation: float = Field(default=5.0, ge=0, le=20, description="Temperature variation range (±°C)")
    rainfall_variation: float = Field(default=20.0, ge=0, le=50, description="Rainfall variation percentage (±%)")
    humidity_variation: float = Field(default=10.0, ge=0, le=30, description="Humidity variation range (±%)")
    scenarios: Optional[List[str]] = Field(
        default=None,
        description="Climate scenarios to analyze: current, rcp26, rcp45, rcp60, rcp85"
    )


class ClimateScenarioResult(BaseModel):
    scenario: str
    temperature_change: float
    rainfall_change_pct: float
    humidity_change: float
    predicted_crop: str
    confidence: float
    stability_score: float


class ClimateAnalysisResponse(BaseModel):
    base_prediction: CropPredictionResponse
    scenarios: List[ClimateScenarioResult]
    vulnerability_score: float
    unstable_recommendations: List[str]
    stability_assessment: str


class SeasonRecommendationInput(BaseModel):
    state: str = Field(..., description="Indian state name")
    district: Optional[str] = Field(default=None, description="District name (optional)")
    crop: Optional[str] = Field(default=None, description="Specific crop to check (optional)")
    season: Optional[str] = Field(default=None, description="Season: kharif, rabi, zaid (optional)")


class CropSeasonInfo(BaseModel):
    crop: str
    season: str
    sowing_period: str
    harvesting_period: str
    suitable_states: List[str]
    temperature_range: str
    rainfall_requirement: str
    weather_suitability: Dict[str, str]


class SeasonRecommendationResponse(BaseModel):
    current_season: str
    recommended_crops: List[CropSeasonInfo]
    state: str
    district: Optional[str]


class FertilizerRecommendationInput(BaseModel):
    crop: str = Field(..., description="Crop name")
    soil_type: str = Field(default="loamy", description="Soil type: sandy, loamy, clayey, laterite, etc.")
    soil_ph: float = Field(default=6.5, ge=3.0, le=9.0, description="Soil pH")
    N: float = Field(default=0, ge=0, le=300, description="Current soil nitrogen (kg/ha)")
    P: float = Field(default=0, ge=0, le=300, description="Current soil phosphorus (kg/ha)")
    K: float = Field(default=0, ge=0, le=300, description="Current soil potassium (kg/ha)")
    area_ha: float = Field(default=1.0, gt=0, description="Land area in hectares")


class OrganicFertilizer(BaseModel):
    name: str
    type: str
    application_rate: str
    nutrients: Dict[str, str]
    benefits: List[str]


class ChemicalFertilizer(BaseModel):
    name: str
    npk_ratio: str
    application_rate: str
    purpose: str


class NutrientDeficiency(BaseModel):
    nutrient: str
    status: str
    severity: str
    symptoms: List[str]


class FertilizerRecommendationResponse(BaseModel):
    crop: str
    soil_type: str
    soil_ph: float
    organic_fertilizers: List[OrganicFertilizer]
    chemical_fertilizers: List[ChemicalFertilizer]
    nutrient_deficiency_analysis: List[NutrientDeficiency]
    npk_recommendation: Dict[str, str]
    ph_management: str


class ProfitEstimationInput(BaseModel):
    crop: str = Field(..., description="Crop name, or 'compare' for multi-crop comparison")
    land_area_ha: float = Field(..., gt=0, description="Land area in hectares")
    expected_yield_per_ha: float = Field(default=0, ge=0, description="Expected yield per hectare (kg/ha), not required for comparison")
    market_price_per_kg: float = Field(default=0, ge=0, description="Market selling price per kg (INR), not required for comparison")
    seed_cost_per_ha: float = Field(default=0, ge=0, description="Seed cost per hectare (INR)")
    fertilizer_cost_per_ha: float = Field(default=0, ge=0, description="Fertilizer cost per hectare (INR)")
    labour_cost_per_ha: float = Field(default=0, ge=0, description="Labour cost per hectare (INR)")
    irrigation_cost_per_ha: float = Field(default=0, ge=0, description="Irrigation cost per hectare (INR)")
    other_cost_per_ha: float = Field(default=0, ge=0, description="Other costs per hectare (INR)")


class ProfitEstimationResult(BaseModel):
    crop: str
    land_area_ha: float
    total_yield_kg: float
    total_revenue: float
    seed_expenses: float
    fertilizer_expenses: float
    labour_expenses: float
    irrigation_expenses: float
    other_expenses: float
    total_expenses: float
    net_profit: float
    profit_per_ha: float
    profit_margin_pct: float
    break_even_price_per_kg: float


class ProfitEstimationResponse(BaseModel):
    estimates: List[ProfitEstimationResult]
    best_crop: Optional[str] = None
    comparison_table: List[Dict[str, Any]]


class MarketPriceInput(BaseModel):
    crop: Optional[str] = Field(default=None, description="Crop name (optional)")
    state: Optional[str] = Field(default=None, description="State name (optional)")
    district: Optional[str] = Field(default=None, description="District name (optional)")
    market: Optional[str] = Field(default=None, description="Market name (optional)")
    days: int = Field(default=30, ge=1, le=1825, description="Number of days of history (up to 1825 for 5-year analysis)")


class MarketPriceRecord(BaseModel):
    date: str
    crop: str
    state: str
    district: str
    market: str
    min_price: float
    max_price: float
    modal_price: float
    unit: str = "INR/quintal"


class MarketPriceResponse(BaseModel):
    current_prices: List[MarketPriceRecord]
    historical_data: Optional[List[MarketPriceRecord]] = None
    price_trend: Optional[Dict[str, Any]] = None
    source: str
    observation_date: Optional[str] = None


class MarketForecastInput(BaseModel):
    crop: str = Field(..., description="Crop name")
    state: str = Field(..., description="State name")
    district: Optional[str] = Field(default=None, description="District name (optional)")
    market: Optional[str] = Field(default=None, description="Market name (optional)")
    forecast_days: int = Field(default=30, ge=1, le=90, description="Forecast horizon in days (30, 60, or 90)")
    model: str = Field(default="auto", description="Model: arima, rf, lr, auto")


class MarketForecastResult(BaseModel):
    date: str
    predicted_price: float
    lower_bound: float
    upper_bound: float


class ModelEvaluation(BaseModel):
    mae: float
    rmse: float
    mape: float
    model_used: str


class MarketForecastResponse(BaseModel):
    crop: str
    state: str
    district: Optional[str]
    market: Optional[str]
    forecast_days: int
    historical_data_points: int
    evaluation: ModelEvaluation
    forecast: List[MarketForecastResult]
    data_sufficient: bool
    warning: Optional[str] = None


class IrrigationRecommendationInput(BaseModel):
    crop: str = Field(..., description="Crop name")
    soil_type: str = Field(..., description="Soil type: sandy, loamy, clayey, black, red, laterite, etc.")
    temperature: float = Field(..., ge=-10, le=50, description="Current temperature (°C)")
    humidity: float = Field(..., ge=0, le=100, description="Current humidity (%)")
    rainfall: float = Field(..., ge=0, le=500, description="Recent rainfall (mm)")
    growth_stage: str = Field(..., description="Growth stage: germination, vegetative, flowering, fruiting, maturity")
    irrigation_method: Optional[str] = Field(default=None, description="Preferred method: drip, sprinkler, surface")


class IrrigationSchedule(BaseModel):
    method: str
    frequency: str
    duration_per_session: str
    water_amount_mm: float
    timing: str


class IrrigationRecommendationResponse(BaseModel):
    crop: str
    soil_type: str
    growth_stage: str
    current_conditions: Dict[str, Any]
    recommended_method: str
    irrigation_schedule: IrrigationSchedule
    alternative_methods: List[IrrigationSchedule]
    water_conservation_tips: List[str]
    critical_periods: List[str]


class DiseasePreventionInput(BaseModel):
    crop: str = Field(..., description="Crop name")
    temperature: float = Field(..., ge=-10, le=50, description="Current temperature (°C)")
    humidity: float = Field(..., ge=0, le=100, description="Current humidity (%)")
    rainfall: float = Field(..., ge=0, le=500, description="Recent rainfall (mm)")
    growth_stage: str = Field(..., description="Growth stage: germination, vegetative, flowering, fruiting, maturity")
    season: str = Field(..., description="Season: kharif, rabi, zaid")


class DiseaseInfo(BaseModel):
    name: str
    type: str
    causal_agent: str
    symptoms: List[str]
    favorable_conditions: Dict[str, str]
    risk_level: str


class PestInfo(BaseModel):
    name: str
    type: str
    symptoms: List[str]
    favorable_conditions: Dict[str, str]
    risk_level: str


class PreventionMeasure(BaseModel):
    measure: str
    type: str
    description: str
    timing: str


class DiseasePreventionResponse(BaseModel):
    crop: str
    current_conditions: Dict[str, Any]
    diseases: List[DiseaseInfo]
    pests: List[PestInfo]
    environmental_risk_assessment: Dict[str, str]
    preventive_measures: List[PreventionMeasure]
    ipm_recommendations: List[str]
    monitoring_schedule: List[str]
    disclaimer: str


class FiveYearHistoryResponse(BaseModel):
    crop: str
    state: str
    district: Optional[str]
    market: Optional[str]
    data_sufficient: bool
    message: Optional[str] = None
    period: Optional[str] = None
    yearly_data: Optional[List[Dict[str, Any]]] = None
    monthly_series: Optional[List[Dict[str, Any]]] = None
    five_year_change_pct: Optional[float] = None
    overall_trend: Optional[str] = None
    total_records: Optional[int] = None
    source: str