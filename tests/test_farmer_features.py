import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_farmer_web_ui_served_without_login():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "KisanMitra" in resp.text
    assert "Nearby Mandis" in resp.text
    assert "password" not in resp.text.lower()


def test_system_status_and_locations():
    st = client.get("/api/v1/system/status")
    assert st.status_code == 200
    assert st.json()["auth_required"] is False

    states = client.get("/api/v1/locations/states").json()["states"]
    assert "Andhra Pradesh" in states
    assert "Telangana" in states

    loc = client.get("/api/v1/locations/resolve?village_or_pin=518001").json()
    assert loc["district"] == "Kurnool"
    assert loc["state"] == "Andhra Pradesh"


def test_nearby_mandis_sorting_and_selling_decision_support():
    resp = client.get(
        "/api/v1/mandis/nearby?commodity=rice&state=Andhra%20Pradesh&district=Kurnool"
        "&sort_by=distance&quantity_quintals=20&transport_cost_per_km=40"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_mandis"] > 1
    mandis = data["mandis"]
    assert all(m["distance_km"] >= 0 for m in mandis)
    assert mandis == sorted(mandis, key=lambda x: (x["distance_km"], -x["modal_price"]))
    # Stored data must never falsely claim to be live when live API is disabled
    assert all(m["is_live"] is False for m in mandis)
    assert all("Stored Price" in m["data_source"] for m in mandis)

    sup = data["selling_decision_support"]
    assert sup is not None
    assert sup["transport_cost_entered"] is True
    assert "best_net_return_mandi" in sup
    assert "highest_modal_price_mandi" in sup
    assert "nearest_mandi" in sup


def test_nearby_mandis_sort_by_modal_price():
    resp = client.get("/api/v1/mandis/nearby?commodity=cotton&state=Maharashtra&sort_by=modal_price")
    assert resp.status_code == 200
    mandis = resp.json()["mandis"]
    assert len(mandis) >= 2
    prices = [m["modal_price"] for m in mandis]
    assert prices == sorted(prices, reverse=True)


def test_nearby_fertilizer_shops():
    resp = client.get("/api/v1/shops/nearby?state=Andhra%20Pradesh&district=Kurnool&organic_only=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_shops"] >= 1
    assert data["shops"][0]["supports_organic"] is True


def test_soil_analysis_and_crop_info_ten_questions():
    soil = client.post(
        "/api/v1/soil/analyze",
        json={"N": 90, "P": 42, "K": 43, "ph": 6.5, "soil_type": "alluvial", "target_crop": "rice"},
    )
    assert soil.status_code == 200
    assert soil.json()["crop_suitability"]["verdict"] in ("Suitable", "Moderately Suitable (Needs Care)")

    info = client.get("/api/v1/crops/info/rice?state=Andhra%20Pradesh")
    assert info.status_code == 200
    answers = info.json()["ten_farmer_answers"]
    for key in [
        "1_which_crop", "2_soil_suitable", "3_best_season", "4_fertilizers",
        "5_cultivation_cost", "6_potential_yield", "7_expected_profit_or_loss",
        "8_best_nearby_mandi", "9_where_to_buy_fertilizer", "10_cultivation_risks",
    ]:
        assert key in answers


def test_farmer_dashboard_and_history_roundtrip():
    dash = client.post(
        "/api/v1/farmer/dashboard",
        json={
            "state": "Telangana",
            "district": "Warangal",
            "soil_type": "red",
            "N": 85, "P": 40, "K": 42, "ph": 6.4,
            "temperature": 27, "humidity": 78, "rainfall": 160,
            "land_area_ha": 1.5,
            "save_history": True,
        },
    )
    assert dash.status_code == 200
    body = dash.json()
    assert body["selected_location"]["state"] == "Telangana"
    assert body["estimated_potential_profit"]["estimated_revenue_inr"] > 0

    hist = client.get("/api/v1/history").json()["records"]
    assert len(hist) >= 1
    rec_id = hist[0]["id"]
    del_resp = client.delete(f"/api/v1/history/{rec_id}")
    assert del_resp.status_code == 200


def test_five_year_history_has_multiyear_data():
    resp = client.get("/api/v1/market/history/5year?crop=rice&state=West%20Bengal")
    assert resp.status_code == 200
    data = resp.json()
    assert data["data_sufficient"] is True
    assert len(data["yearly_data"]) >= 5
