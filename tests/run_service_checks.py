"""
Standalone verification script runnable in Python 3.14 without requiring pytest/fastapi/uvicorn
when validating service logic, ML model, SQL schema, datasets, and frontend assets offline.
"""
import py_compile
import sys
import types
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 1. Syntax compile check on all app & test files
py_files = list((ROOT / "app").rglob("*.py")) + list((ROOT / "sql").rglob("*.py")) + list((ROOT / "tests").rglob("*.py"))
for f in py_files:
    py_compile.compile(str(f), doraise=True)
print(f"[PASS] Syntax check passed for {len(py_files)} Python files.")

# 2. If fastapi/pydantic are missing in this environment, provide lightweight shims
# ONLY inside this offline check script so we can test all real service classes directly.
try:
    import pydantic  # noqa: F401
    import pydantic_settings  # noqa: F401
except ImportError:
    class _BaseModel:
        def __init__(self, **kwargs):
            for k, v in self.__class__.__annotations__.items():
                if k in kwargs:
                    setattr(self, k, kwargs[k])
                elif hasattr(self.__class__, k):
                    val = getattr(self.__class__, k)
                    setattr(self, k, val.default if isinstance(val, _FieldInfo) else val)
                else:
                    setattr(self, k, None)
            for k, v in kwargs.items():
                setattr(self, k, v)

        def model_dump(self):
            return dict(self.__dict__)

    class _FieldInfo:
        def __init__(self, default=None, **_kwargs):
            self.default = None if default is ... else default

    def _Field(default=None, **kwargs):
        return _FieldInfo(default=default, **kwargs)

    def _field_validator(*_a, **_kw):
        return lambda fn: fn

    pydantic_mod = types.ModuleType("pydantic")
    pydantic_mod.BaseModel = _BaseModel
    pydantic_mod.Field = _Field
    pydantic_mod.field_validator = _field_validator
    sys.modules["pydantic"] = pydantic_mod

    class _BaseSettings:
        def __init__(self):
            for k, v in self.__class__.__dict__.items():
                if not k.startswith("_") and not callable(v) and k != "model_config":
                    setattr(self, k, v)

    ps_mod = types.ModuleType("pydantic_settings")
    ps_mod.BaseSettings = _BaseSettings
    ps_mod.SettingsConfigDict = lambda **kw: kw
    sys.modules["pydantic_settings"] = ps_mod

# Use a temporary SQLite fallback DB path for clean isolated verification
from app.core.config import get_settings
settings = get_settings()
test_db = ROOT / "data" / "test_verify.db"
if test_db.exists():
    test_db.unlink()
settings.SQLITE_FALLBACK_PATH = test_db
settings.ALLOW_SQLITE_FALLBACK = True

from app.db.database import db_manager
db_manager._initialized = False
db_manager.ensure_initialized()
print("[PASS] Database initialized & seeded:", db_manager.get_status()["backend"])

from app.services.crop_model import crop_model_service
from app.services.location_service import location_service, haversine_km
from app.services.mandi_service import nearby_mandi_service
from app.services.market_service import market_price_service
from app.services.profit_service import profit_estimation_service
from app.services.fertilizer_service import fertilizer_recommendation_service
from app.services.farmer_advisor_service import farmer_advisor_service
from app.schemas.crop import ProfitEstimationInput, FertilizerRecommendationInput
from app.db.repository import agri_repository

# 3. ML Crop Prediction check
pred = crop_model_service.predict({
    "N": 90, "P": 42, "K": 43, "temperature": 20.9, "humidity": 82, "ph": 6.5, "rainfall": 202.9
})
assert pred["recommended_crop"] == "rice", f"Unexpected crop: {pred}"
assert len(pred["top3"]) == 3
print(f"[PASS] Crop ML prediction: {pred['recommended_crop']} ({pred['confidence']})")

# 4. Location & Haversine check
loc = location_service.resolve(village_or_pin="518001")
assert loc["district"] == "Kurnool" and loc["state"] == "Andhra Pradesh"
dist_same = haversine_km(15.8281, 78.0373, 15.8281, 78.0373)
assert dist_same == 0.0
print(f"[PASS] Location PIN lookup & Haversine distance verified ({loc['town_or_village']}).")

# 5. Nearby Mandi + Transport Cost Decision Support check
# Scenario where higher modal price mandi is much farther, so transport cost flips best net return!
mandi_res = nearby_mandi_service.find_nearby_mandis(
    commodity="groundnut",
    state="Andhra Pradesh",
    district="Kurnool",
    quantity_quintals=5.0,
    transport_cost_per_km=40.0,
    sort_by="distance",
)
assert mandi_res["total_mandis"] >= 2
assert all(m["is_live"] is False for m in mandi_res["mandis"])
sup = mandi_res["selling_decision_support"]
assert sup["transport_cost_entered"] is True
assert sup["best_net_return_mandi"]["estimated_net_amount"] >= sup["highest_modal_price_mandi"]["estimated_net_amount"]
print(f"[PASS] Nearby Mandis & Transport Net-Return Decision Support verified: {sup['decision_summary'][:110]}...")

# Verify modal_price sorting
mandi_sorted_price = nearby_mandi_service.find_nearby_mandis(commodity="rice", sort_by="modal_price")
prices = [m["modal_price"] for m in mandi_sorted_price["mandis"]]
assert prices == sorted(prices, reverse=True)
print("[PASS] Mandi sorting by highest modal price verified.")

# 6. Five-Year Price Comparison from DB
fy = market_price_service.get_five_year_history("rice", "West Bengal")
assert fy["data_sufficient"] is True, fy
assert len(fy["yearly_data"]) >= 5
assert len(fy["monthly_series"]) == 60
print(f"[PASS] 5-Year historical comparison verified ({fy['period']}, {fy['total_records']} records).")

# 7. Profit Estimator sanity (INR/kg fix!)
prof = profit_estimation_service.estimate(ProfitEstimationInput(
    crop="rice", land_area_ha=1.0, expected_yield_per_ha=0, market_price_per_kg=0,
    seed_cost_per_ha=0, fertilizer_cost_per_ha=0, labour_cost_per_ha=0, irrigation_cost_per_ha=0, other_cost_per_ha=0
))
est = prof.estimates[0]
assert 50000 <= est.total_revenue <= 200000, f"Unrealistic revenue: {est.total_revenue}"
print(f"[PASS] Profit estimator INR/kg verified: revenue={est.total_revenue}, expenses={est.total_expenses}, net={est.net_profit}")

# 8. Fertilizer recommendation bags check
fert = fertilizer_recommendation_service.recommend(FertilizerRecommendationInput(
    crop="rice", soil_type="loamy", soil_ph=6.5, N=50, P=30, K=40, area_ha=2.0
))
assert any("bags" in c.application_rate for c in fert.chemical_fertilizers)
print("[PASS] Fertilizer bag calculations verified.")

# 9. Farmer Dashboard, Soil Analysis, 10-Question Crop Info, Shops & History CRUD
dash = farmer_advisor_service.get_dashboard_overview(
    state="Telangana", district="Warangal", N=90, P=42, K=43, ph=6.5,
    temperature=25, humidity=78, rainfall=180, land_area_ha=1.0, save_history=True
)
assert len(dash["latest_crop_prices"]) > 0
assert len(dash["nearby_fertilizer_shops"]) > 0
hist = agri_repository.list_prediction_history()
assert len(hist) == 1
agri_repository.delete_prediction_history(hist[0]["id"])
assert len(agri_repository.list_prediction_history()) == 0

info = farmer_advisor_service.get_crop_information("rice", state="Andhra Pradesh")
assert len(info["ten_farmer_answers"]) == 10
print("[PASS] Dashboard, Soil Analysis, 10-Question Crop Info, Shops & History CRUD verified.")

# 10. Static HTML/CSS/JS checks
for asset in ["index.html", "styles.css", "i18n.js", "charts.js", "app.js"]:
    p = ROOT / "app" / "static" / asset
    assert p.exists() and p.stat().st_size > 200, f"Missing/empty asset: {asset}"
html_txt = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
assert "password" not in html_txt.lower(), "Unexpected login/password UI found!"
assert "తెలుగు" in html_txt
print("[PASS] Frontend UI assets verified (zero login fields, Telugu support present).")

if test_db.exists():
    test_db.unlink()
print("\nALL SERVICE & DATA CHECKS PASSED!")
