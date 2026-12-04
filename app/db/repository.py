import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.db.database import db_manager


class AgricultureRepository:
    """Data access layer over MySQL (with honest local fallback when MySQL isn't connected)."""

    def get_states(self) -> List[str]:
        rows = db_manager.query_all(
            "SELECT DISTINCT state FROM location_directory ORDER BY state"
        )
        return [r["state"] for r in rows]

    def get_districts(self, state: Optional[str] = None) -> List[str]:
        if state:
            rows = db_manager.query_all(
                "SELECT DISTINCT district FROM location_directory WHERE LOWER(state) = LOWER(%s) ORDER BY district",
                (state,),
            )
        else:
            rows = db_manager.query_all(
                "SELECT DISTINCT district FROM location_directory ORDER BY district"
            )
        return [r["district"] for r in rows]

    def get_locations(self, state: Optional[str] = None, district: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if state:
            clauses.append("LOWER(state) = LOWER(%s)")
            params.append(state)
        if district:
            clauses.append("LOWER(district) = LOWER(%s)")
            params.append(district)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return db_manager.query_all(
            f"SELECT * FROM location_directory {where} ORDER BY state, district, town_or_village",
            tuple(params),
        )

    def find_location_by_pin_or_town(self, query: str) -> Optional[Dict[str, Any]]:
        q = (query or "").strip()
        if not q:
            return None
        row = db_manager.query_one(
            "SELECT * FROM location_directory WHERE pincode = %s LIMIT 1",
            (q,),
        )
        if row:
            return row
        like_q = f"%{q}%"
        return db_manager.query_one(
            """SELECT * FROM location_directory
               WHERE LOWER(town_or_village) LIKE LOWER(%s)
                  OR LOWER(district) LIKE LOWER(%s)
               LIMIT 1""",
            (like_q, like_q),
        )

    def get_mandis_with_latest_prices(
        self,
        commodity: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if commodity:
            clauses.append("LOWER(mp.commodity) = LOWER(%s)")
            params.append(commodity)
        if state:
            clauses.append("LOWER(m.state) = LOWER(%s)")
            params.append(state)
        if district:
            clauses.append("LOWER(m.district) = LOWER(%s)")
            params.append(district)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT m.id AS mandi_id, m.name AS mandi_name, m.state, m.district,
                   m.town_or_village, m.pincode, m.address, m.latitude, m.longitude,
                   m.market_type, m.contact_phone,
                   mp.commodity, mp.price_date, mp.observed_at,
                   mp.min_price, mp.max_price, mp.modal_price, mp.unit,
                   mp.data_source, mp.is_live
            FROM mandis m
            JOIN mandi_prices mp ON mp.mandi_id = m.id
            {where}
            ORDER BY mp.observed_at DESC, mp.modal_price DESC
        """
        return db_manager.query_all(sql, tuple(params))

    def get_all_mandis(self, state: Optional[str] = None, district: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if state:
            clauses.append("LOWER(state) = LOWER(%s)")
            params.append(state)
        if district:
            clauses.append("LOWER(district) = LOWER(%s)")
            params.append(district)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return db_manager.query_all(f"SELECT * FROM mandis {where} ORDER BY state, district, name", tuple(params))

    def get_available_commodities(self) -> List[str]:
        rows = db_manager.query_all(
            "SELECT DISTINCT commodity FROM mandi_prices ORDER BY commodity"
        )
        return [r["commodity"] for r in rows]

    def update_stored_mandi_price(
        self,
        mandi_id: int,
        commodity: str,
        min_price: float,
        max_price: float,
        modal_price: float,
        observed_at: Optional[str] = None,
        data_source: str = "mysql_manual_entry",
        is_live: int = 0,
    ) -> int:
        obs = observed_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        p_date = obs[:10]
        existing = db_manager.query_one(
            "SELECT id FROM mandi_prices WHERE mandi_id = %s AND LOWER(commodity) = LOWER(%s) LIMIT 1",
            (mandi_id, commodity),
        )
        if existing:
            db_manager.execute(
                """UPDATE mandi_prices
                   SET price_date=%s, observed_at=%s, min_price=%s, max_price=%s,
                       modal_price=%s, data_source=%s, is_live=%s
                   WHERE id=%s""",
                (p_date, obs, min_price, max_price, modal_price, data_source, is_live, existing["id"]),
            )
            return existing["id"]
        return db_manager.execute(
            """INSERT INTO mandi_prices
               (mandi_id, commodity, price_date, observed_at, min_price, max_price, modal_price, unit, data_source, is_live)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'INR/quintal', %s, %s)""",
            (mandi_id, commodity.lower(), p_date, obs, min_price, max_price, modal_price, data_source, is_live),
        )

    def get_historical_prices(
        self,
        crop: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        days: int = 365,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if crop:
            clauses.append("LOWER(crop) = LOWER(%s)")
            params.append(crop)
        if state:
            clauses.append("LOWER(state) = LOWER(%s)")
            params.append(state)
        if district:
            clauses.append("LOWER(district) = LOWER(%s)")
            params.append(district)
        if market:
            clauses.append("LOWER(market) = LOWER(%s)")
            params.append(market)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        max_row = db_manager.query_one(
            f"SELECT MAX(price_date) AS max_d FROM historical_prices {where}",
            tuple(params),
        )
        if not max_row or not max_row.get("max_d"):
            return []

        max_date_str = str(max_row["max_d"])[:10]
        latest_dt = datetime.strptime(max_date_str, "%Y-%m-%d")
        cutoff_str = (latest_dt - timedelta(days=days)).strftime("%Y-%m-%d")

        date_clause = "price_date >= %s"
        full_where = f"{where} AND {date_clause}" if where else f"WHERE {date_clause}"
        params.append(cutoff_str)
        return db_manager.query_all(
            f"SELECT * FROM historical_prices {full_where} ORDER BY price_date ASC",
            tuple(params),
        )

    def get_fertilizer_shops(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
        organic_only: bool = False,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if state:
            clauses.append("LOWER(state) = LOWER(%s)")
            params.append(state)
        if district:
            clauses.append("LOWER(district) = LOWER(%s)")
            params.append(district)
        if organic_only:
            clauses.append("supports_organic = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = db_manager.query_all(f"SELECT * FROM fertilizer_shops {where}", tuple(params))
        for r in rows:
            try:
                r["available_fertilizers"] = json.loads(r["available_fertilizers"])
            except Exception:
                r["available_fertilizers"] = []
        return rows

    def save_prediction_history(self, record: Dict[str, Any]) -> int:
        return db_manager.execute(
            """INSERT INTO prediction_history
               (created_at, state, district, village_or_pin, soil_type, N, P, K, ph,
                temperature, humidity, rainfall, land_area_ha, recommended_crop,
                confidence, reliable, top3_json, estimated_cost_inr, estimated_profit_inr, notes)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                record.get("state", ""),
                record.get("district", ""),
                record.get("village_or_pin", ""),
                record.get("soil_type", "loamy"),
                float(record["N"]),
                float(record["P"]),
                float(record["K"]),
                float(record["ph"]),
                float(record["temperature"]),
                float(record["humidity"]),
                float(record["rainfall"]),
                float(record.get("land_area_ha", 1.0)),
                record["recommended_crop"],
                float(record["confidence"]),
                1 if record.get("reliable", True) else 0,
                json.dumps(record.get("top3", [])),
                record.get("estimated_cost_inr"),
                record.get("estimated_profit_inr"),
                record.get("notes", ""),
            ),
        )

    def list_prediction_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        rows = db_manager.query_all(
            "SELECT * FROM prediction_history ORDER BY id DESC LIMIT %s",
            (limit,),
        )
        for r in rows:
            r["created_at"] = str(r["created_at"])
            r["reliable"] = bool(r["reliable"])
            try:
                r["top3"] = json.loads(r.get("top3_json") or "[]")
            except Exception:
                r["top3"] = []
        return rows

    def delete_prediction_history(self, record_id: int) -> None:
        db_manager.execute("DELETE FROM prediction_history WHERE id = %s", (record_id,))


agri_repository = AgricultureRepository()
