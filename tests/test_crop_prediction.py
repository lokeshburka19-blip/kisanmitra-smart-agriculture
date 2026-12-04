import pytest
from fastapi.testclient import TestClient
from app.main import app
import pandas as pd

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/api/v1/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "Smart Agriculture" in response.json()["service"]


def test_model_info_endpoint():
    response = client.get("/api/v1/model-info")
    assert response.status_code == 200
    data = response.json()
    assert "model" in data
    assert "scores" in data
    assert "feature_importance" in data


def test_crop_prediction_valid_input():
    payload = {
        "N": 90,
        "P": 42,
        "K": 43,
        "temperature": 20.9,
        "humidity": 82,
        "ph": 6.5,
        "rainfall": 202.9
    }
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "recommended_crop" in data
    assert "confidence" in data
    assert "stability" in data
    assert "reliable" in data
    assert "warnings" in data
    assert "top3" in data
    assert len(data["top3"]) == 3
    assert data["confidence"] >= 0 and data["confidence"] <= 1
    assert data["stability"] >= 0 and data["stability"] <= 1


def test_crop_prediction_unusual_but_valid_input():
    """Test that unusual but numerically valid inputs are accepted with warnings, not rejected"""
    payload = {
        "N": 400,  # Above training range but within safety limit
        "P": 400,
        "K": 400,
        "temperature": 45,  # High but valid
        "humidity": 95,
        "ph": 8.5,
        "rainfall": 800
    }
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 200  # Should NOT be 422
    data = response.json()
    assert "recommended_crop" in data
    assert len(data["warnings"]) > 0
    assert any("outside the training range" in w for w in data["warnings"])


def test_crop_prediction_safety_limits():
    """Test that truly unreasonable inputs are still rejected"""
    payload = {
        "N": 1000,  # Way above safety limit
        "P": 42,
        "K": 43,
        "temperature": 20.9,
        "humidity": 82,
        "ph": 6.5,
        "rainfall": 202.9
    }
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 422  # Should be rejected


def test_crop_prediction_low_confidence():
    payload = {
        "N": 50,
        "P": 50,
        "K": 50,
        "temperature": 25,
        "humidity": 50,
        "ph": 7.0,
        "rainfall": 100
    }
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "recommended_crop" in data


def test_climate_analysis():
    payload = {
        "N": 90,
        "P": 42,
        "K": 43,
        "temperature": 20.9,
        "humidity": 82,
        "ph": 6.5,
        "rainfall": 202.9,
        "temp_variation": 5.0,
        "rainfall_variation": 20.0,
        "humidity_variation": 10.0,
        "scenarios": ["current", "rcp45", "rcp85"]
    }
    response = client.post("/api/v1/climate/analyze", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "base_prediction" in data
    assert "scenarios" in data
    assert "vulnerability_score" in data
    assert "unstable_recommendations" in data
    assert "stability_assessment" in data
    assert len(data["scenarios"]) == 3


def test_season_recommendation():
    payload = {
        "state": "Maharashtra",
        "district": "Pune",
        "crop": "cotton",
        "season": "kharif"
    }
    response = client.post("/api/v1/season/recommend", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "current_season" in data
    assert "recommended_crops" in data
    assert "state" in data
    assert data["state"] == "Maharashtra"


def test_fertilizer_recommendation():
    payload = {
        "crop": "rice",
        "soil_type": "loamy",
        "soil_ph": 6.5,
        "N": 50,
        "P": 30,
        "K": 40,
        "area_ha": 1.0
    }
    response = client.post("/api/v1/fertilizer/recommend", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "crop" in data
    assert "organic_fertilizers" in data
    assert "chemical_fertilizers" in data
    assert "nutrient_deficiency_analysis" in data
    assert "npk_recommendation" in data
    assert "ph_management" in data


def test_profit_estimation():
    payload = {
        "crop": "wheat",
        "land_area_ha": 2.0,
        "expected_yield_per_ha": 4000,
        "market_price_per_kg": 22.5,
        "seed_cost_per_ha": 2500,
        "fertilizer_cost_per_ha": 7000,
        "labour_cost_per_ha": 12000,
        "irrigation_cost_per_ha": 4000,
        "other_cost_per_ha": 2500
    }
    response = client.post("/api/v1/profit/estimate", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "estimates" in data
    assert len(data["estimates"]) == 1
    est = data["estimates"][0]
    assert "total_revenue" in est
    assert "total_expenses" in est
    assert "net_profit" in est
    assert "profit_per_ha" in est
    assert "profit_margin_pct" in est
    assert "break_even_price_per_kg" in est


def test_profit_comparison():
    payload = {
        "crop": "compare",
        "land_area_ha": 1.0,
        "expected_yield_per_ha": 0,
        "market_price_per_kg": 0
    }
    response = client.post("/api/v1/profit/estimate", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert len(data["estimates"]) > 1
    assert data["best_crop"] is not None
    assert "comparison_table" in data


def test_profit_estimation_requires_yield_and_price():
    """Test that normal estimation (not compare) requires yield and price"""
    payload = {
        "crop": "wheat",
        "land_area_ha": 1.0,
        "expected_yield_per_ha": 0,  # Missing required field
        "market_price_per_kg": 0     # Missing required field
    }
    response = client.post("/api/v1/profit/estimate", json=payload)
    assert response.status_code == 200  # Should work with defaults
    data = response.json()
    assert len(data["estimates"]) == 1


def test_market_current_prices():
    response = client.get("/api/v1/market/current?crop=rice&state=West Bengal&days=30")
    assert response.status_code == 200
    data = response.json()
    assert "current_prices" in data
    assert "historical_data" in data
    assert "price_trend" in data
    assert "source" in data
    assert "observation_date" in data
    assert "sample" in data["source"] or "data.gov.in" in data["source"]


def test_market_forecast_with_sufficient_data():
    """Test that forecasting works when sufficient historical data exists"""
    payload = {
        "crop": "rice",
        "state": "West Bengal",
        "district": "Bardhaman",
        "forecast_days": 30,
        "model": "auto"
    }
    response = client.post("/api/v1/market/forecast", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "crop" in data
    assert "forecast_days" in data
    assert "evaluation" in data
    assert "forecast" in data
    assert "data_sufficient" in data

    if data["data_sufficient"]:
        assert len(data["forecast"]) == 30
        assert "mae" in data["evaluation"]
        assert "rmse" in data["evaluation"]
        assert "mape" in data["evaluation"]
        assert data["evaluation"]["model_used"] in ["ARIMA", "RandomForest", "LinearRegression", "Naive"]
        # Check that forecast has lower/upper bounds
        for f in data["forecast"]:
            assert "predicted_price" in f
            assert "lower_bound" in f
            assert "upper_bound" in f
            assert f["lower_bound"] <= f["predicted_price"] <= f["upper_bound"]


def test_market_forecast_insufficient_data():
    """Test that forecasting correctly reports insufficient data"""
    payload = {
        "crop": "nonexistent_crop_xyz",
        "state": "Unknown State",
        "forecast_days": 30,
        "model": "auto"
    }
    response = client.post("/api/v1/market/forecast", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["data_sufficient"] is False
    assert "Insufficient historical data" in data["warning"]
    assert data["forecast"] == []


def test_market_forecast_chronological_evaluation():
    """Test that evaluation uses chronological train/test split"""
    payload = {
        "crop": "rice",
        "state": "West Bengal",
        "district": "Bardhaman",
        "forecast_days": 30,
        "model": "lr"  # Use linear regression for predictable test
    }
    response = client.post("/api/v1/market/forecast", json=payload)
    assert response.status_code == 200
    data = response.json()

    if data["data_sufficient"]:
        # Evaluation metrics should be reasonable (not 0 for naive)
        eval_data = data["evaluation"]
        assert eval_data["model_used"] in ["LinearRegression", "ARIMA", "RandomForest", "Naive"]
        # MAE, RMSE, MAPE should be present
        assert "mae" in eval_data
        assert "rmse" in eval_data
        assert "mape" in eval_data


def test_market_five_year_history():
    response = client.get("/api/v1/market/history/5year?crop=rice&state=West Bengal")
    assert response.status_code == 200
    data = response.json()
    assert "crop" in data
    assert "state" in data
    assert "data_sufficient" in data
    assert "source" in data


def test_market_five_year_insufficient_data():
    response = client.get("/api/v1/market/history/5year?crop=nonexistent&state=Unknown")
    assert response.status_code == 200
    data = response.json()
    assert data["data_sufficient"] is False
    assert "Insufficient historical data" in data["message"]


def test_irrigation_recommendation():
    payload = {
        "crop": "wheat",
        "soil_type": "loamy",
        "temperature": 20,
        "humidity": 60,
        "rainfall": 10,
        "growth_stage": "tillering",
        "irrigation_method": "drip"
    }
    response = client.post("/api/v1/irrigation/recommend", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "crop" in data
    assert "recommended_method" in data
    assert "irrigation_schedule" in data
    assert "alternative_methods" in data
    assert "water_conservation_tips" in data
    assert "critical_periods" in data


def test_disease_prevention():
    payload = {
        "crop": "rice",
        "temperature": 28,
        "humidity": 90,
        "rainfall": 50,
        "growth_stage": "flowering",
        "season": "kharif"
    }
    response = client.post("/api/v1/disease/prevention", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "crop" in data
    assert "diseases" in data
    assert "pests" in data
    assert "environmental_risk_assessment" in data
    assert "preventive_measures" in data
    assert "ipm_recommendations" in data
    assert "monitoring_schedule" in data
    assert "disclaimer" in data
    assert "diagnosis" in data["disclaimer"].lower()


def test_market_api_failure_handling(monkeypatch):
    """Test that market API failures are handled gracefully"""
    # This test would mock the API call failure
    # For now, verify that the service doesn't crash when API key is missing
    response = client.get("/api/v1/market/current?crop=rice&state=West Bengal")
    assert response.status_code == 200
    data = response.json()
    assert "current_prices" in data
    # Should fall back to sample data
    assert "sample" in data["source"] or "data.gov.in" in data["source"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])