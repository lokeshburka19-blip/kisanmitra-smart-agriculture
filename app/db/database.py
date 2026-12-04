import csv
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import get_settings

logger = logging.getLogger(__name__)

try:
    import pymysql
    import pymysql.cursors
    PYMYSQL_AVAILABLE = True
except ImportError:
    PYMYSQL_AVAILABLE = False

try:
    import mysql.connector
    MYSQL_CONNECTOR_AVAILABLE = True
except ImportError:
    MYSQL_CONNECTOR_AVAILABLE = False


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS location_directory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    town_or_village TEXT NOT NULL,
    pincode TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    typical_soil_type TEXT DEFAULT 'loamy'
);
CREATE INDEX IF NOT EXISTS idx_loc_state_district ON location_directory(state, district);
CREATE INDEX IF NOT EXISTS idx_loc_pincode ON location_directory(pincode);

CREATE TABLE IF NOT EXISTS mandis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    town_or_village TEXT NOT NULL,
    pincode TEXT NOT NULL,
    address TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    market_type TEXT DEFAULT 'APMC Regulated Mandi',
    contact_phone TEXT DEFAULT '',
    UNIQUE(name, district, state)
);

CREATE TABLE IF NOT EXISTS mandi_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mandi_id INTEGER NOT NULL,
    commodity TEXT NOT NULL,
    price_date TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    min_price REAL NOT NULL,
    max_price REAL NOT NULL,
    modal_price REAL NOT NULL,
    unit TEXT NOT NULL DEFAULT 'INR/quintal',
    data_source TEXT NOT NULL DEFAULT 'mysql_stored',
    is_live INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (mandi_id) REFERENCES mandis(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_mp_commodity_date ON mandi_prices(commodity, price_date);

CREATE TABLE IF NOT EXISTS historical_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    price_date TEXT NOT NULL,
    crop TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    market TEXT NOT NULL,
    min_price REAL NOT NULL,
    max_price REAL NOT NULL,
    modal_price REAL NOT NULL,
    unit TEXT NOT NULL DEFAULT 'INR/quintal',
    data_source TEXT NOT NULL DEFAULT 'mysql_stored'
);
CREATE INDEX IF NOT EXISTS idx_hp_crop_state_date ON historical_prices(crop, state, price_date);

CREATE TABLE IF NOT EXISTS fertilizer_shops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_name TEXT NOT NULL,
    shop_type TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    town_or_village TEXT NOT NULL,
    pincode TEXT NOT NULL,
    address TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    phone TEXT DEFAULT '',
    timings TEXT DEFAULT '9:00 AM - 6:00 PM (Mon-Sat)',
    available_fertilizers TEXT NOT NULL,
    supports_organic INTEGER NOT NULL DEFAULT 1,
    UNIQUE(shop_name, pincode)
);

CREATE TABLE IF NOT EXISTS prediction_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    state TEXT DEFAULT '',
    district TEXT DEFAULT '',
    village_or_pin TEXT DEFAULT '',
    soil_type TEXT DEFAULT 'loamy',
    N REAL NOT NULL,
    P REAL NOT NULL,
    K REAL NOT NULL,
    ph REAL NOT NULL,
    temperature REAL NOT NULL,
    humidity REAL NOT NULL,
    rainfall REAL NOT NULL,
    land_area_ha REAL DEFAULT 1.0,
    recommended_crop TEXT NOT NULL,
    confidence REAL NOT NULL,
    reliable INTEGER NOT NULL DEFAULT 1,
    top3_json TEXT NOT NULL,
    estimated_cost_inr REAL DEFAULT NULL,
    estimated_profit_inr REAL DEFAULT NULL,
    notes TEXT DEFAULT ''
);
"""


class DatabaseManager:
    """Manages MySQL primary storage with optional offline SQLite fallback."""

    def __init__(self):
        self.settings = get_settings()
        self.active_backend: str = "uninitialized"
        self.last_error: Optional[str] = None
        self._initialized: bool = False

    def ensure_initialized(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        if self.settings.DB_BACKEND.lower() == "mysql":
            if self._try_init_mysql():
                return

        if self.settings.ALLOW_SQLITE_FALLBACK:
            self._init_sqlite()
        else:
            raise RuntimeError(f"MySQL unavailable and SQLite fallback disabled: {self.last_error}")

    def _try_init_mysql(self) -> bool:
        if not PYMYSQL_AVAILABLE and not MYSQL_CONNECTOR_AVAILABLE:
            self.last_error = "Neither pymysql nor mysql-connector-python is installed."
            logger.warning(self.last_error)
            return False

        try:
            # Create database if missing
            conn = self._open_mysql_raw(database=None)
            try:
                cur = conn.cursor()
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{self.settings.MYSQL_DATABASE}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                conn.commit()
            finally:
                conn.close()

            # Create tables from sql/schema.sql statements
            conn = self._open_mysql_raw(database=self.settings.MYSQL_DATABASE)
            try:
                schema_path = self.settings.BASE_DIR / "sql" / "schema.sql"
                if schema_path.exists():
                    sql_text = schema_path.read_text(encoding="utf-8")
                    cur = conn.cursor()
                    for stmt in sql_text.split(";"):
                        cleaned = "\n".join(
                            line for line in stmt.splitlines()
                            if not line.strip().startswith("--")
                        ).strip()
                        if not cleaned or cleaned.upper().startswith(("CREATE DATABASE", "USE ")):
                            continue
                        cur.execute(cleaned)
                    conn.commit()
            finally:
                conn.close()

            self.active_backend = "mysql"
            self.last_error = None
            self.seed_if_empty()
            logger.info("Connected and initialized MySQL backend.")
            return True
        except Exception as exc:
            self.last_error = str(exc)
            logger.warning(f"MySQL connection failed ({exc}); checking fallback.")
            return False

    def _open_mysql_raw(self, database: Optional[str]):
        if PYMYSQL_AVAILABLE:
            kwargs: Dict[str, Any] = {
                "host": self.settings.MYSQL_HOST,
                "port": self.settings.MYSQL_PORT,
                "user": self.settings.MYSQL_USER,
                "password": self.settings.MYSQL_PASSWORD,
                "charset": "utf8mb4",
                "cursorclass": pymysql.cursors.DictCursor,
                "connect_timeout": 4,
            }
            if database:
                kwargs["database"] = database
            return pymysql.connect(**kwargs)

        kwargs = {
            "host": self.settings.MYSQL_HOST,
            "port": self.settings.MYSQL_PORT,
            "user": self.settings.MYSQL_USER,
            "password": self.settings.MYSQL_PASSWORD,
            "connection_timeout": 4,
        }
        if database:
            kwargs["database"] = database
        return mysql.connector.connect(**kwargs)

    def _init_sqlite(self) -> None:
        db_path: Path = self.settings.SQLITE_FALLBACK_PATH
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        try:
            conn.executescript(SQLITE_SCHEMA)
            conn.commit()
        finally:
            conn.close()
        self.active_backend = "sqlite_fallback"
        self.seed_if_empty()
        logger.info(f"Initialized SQLite fallback store at {db_path}")

    def _get_connection(self):
        self.ensure_initialized()
        if self.active_backend == "mysql":
            return self._open_mysql_raw(database=self.settings.MYSQL_DATABASE)
        conn = sqlite3.connect(str(self.settings.SQLITE_FALLBACK_PATH))
        conn.row_factory = sqlite3.Row
        return conn

    def _adapt_sql(self, sql: str) -> str:
        if self.active_backend == "sqlite_fallback":
            return sql.replace("%s", "?")
        return sql

    def query_all(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        try:
            q = self._adapt_sql(sql)
            if self.active_backend == "mysql" and not PYMYSQL_AVAILABLE:
                cur = conn.cursor(dictionary=True)
            else:
                cur = conn.cursor()
            cur.execute(q, params)
            rows = cur.fetchall()
            if self.active_backend == "sqlite_fallback":
                return [dict(r) for r in rows]
            return list(rows)
        finally:
            conn.close()

    def query_one(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        rows = self.query_all(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: Tuple[Any, ...] = ()) -> int:
        conn = self._get_connection()
        try:
            q = self._adapt_sql(sql)
            cur = conn.cursor()
            cur.execute(q, params)
            conn.commit()
            return getattr(cur, "lastrowid", 0) or 0
        finally:
            conn.close()

    def executemany(self, sql: str, seq_of_params: List[Tuple[Any, ...]]) -> None:
        if not seq_of_params:
            return
        conn = self._get_connection()
        try:
            q = self._adapt_sql(sql)
            cur = conn.cursor()
            cur.executemany(q, seq_of_params)
            conn.commit()
        finally:
            conn.close()

    def get_status(self) -> Dict[str, Any]:
        self.ensure_initialized()
        if self.active_backend == "mysql":
            return {
                "backend": "mysql",
                "connected": True,
                "label": f"MySQL ({self.settings.MYSQL_HOST}:{self.settings.MYSQL_PORT}/{self.settings.MYSQL_DATABASE})",
                "error": None,
            }
        return {
            "backend": "sqlite_fallback",
            "connected": False,
            "label": "Local SQLite Fallback (Configure MySQL credentials in .env for MySQL mode)",
            "error": self.last_error,
        }

    def seed_if_empty(self) -> None:
        """Seed location directory, mandis, latest stored mandi prices, historical prices, and fertilizer shops."""
        source_tag = "mysql_stored" if self.active_backend == "mysql" else "local_stored_fallback"

        loc_count = (self.query_one("SELECT COUNT(*) AS cnt FROM location_directory") or {}).get("cnt", 0)
        if loc_count == 0 and self.settings.LOCATIONS_DATA_PATH.exists():
            locs = json.loads(self.settings.LOCATIONS_DATA_PATH.read_text(encoding="utf-8"))
            self.executemany(
                """INSERT INTO location_directory
                   (state, district, town_or_village, pincode, latitude, longitude, typical_soil_type)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [
                    (
                        item["state"], item["district"], item["town_or_village"],
                        item["pincode"], item["latitude"], item["longitude"],
                        item.get("typical_soil_type", "loamy"),
                    )
                    for item in locs
                ],
            )

        mandi_count = (self.query_one("SELECT COUNT(*) AS cnt FROM mandis") or {}).get("cnt", 0)
        if mandi_count == 0 and self.settings.MANDIS_CATALOG_PATH.exists():
            mandis = json.loads(self.settings.MANDIS_CATALOG_PATH.read_text(encoding="utf-8"))
            now_dt = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            today_d = datetime.now().strftime("%Y-%m-%d")
            for m in mandis:
                mandi_id = self.execute(
                    """INSERT INTO mandis
                       (name, state, district, town_or_village, pincode, address, latitude, longitude, market_type, contact_phone)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        m["name"], m["state"], m["district"], m["town_or_village"],
                        m["pincode"], m["address"], m["latitude"], m["longitude"],
                        m.get("market_type", "APMC Regulated Mandi"), m.get("contact_phone", ""),
                    ),
                )
                price_rows = []
                for comm, modal in m.get("commodities", {}).items():
                    spread = max(15.0, round(float(modal) * 0.045 / 5.0) * 5.0)
                    price_rows.append((
                        mandi_id, comm.lower(), today_d, now_dt,
                        float(modal) - spread, float(modal) + spread, float(modal),
                        "INR/quintal", source_tag, 0,
                    ))
                self.executemany(
                    """INSERT INTO mandi_prices
                       (mandi_id, commodity, price_date, observed_at, min_price, max_price, modal_price, unit, data_source, is_live)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    price_rows,
                )

        hist_count = (self.query_one("SELECT COUNT(*) AS cnt FROM historical_prices") or {}).get("cnt", 0)
        if hist_count == 0 and self.settings.MARKET_DATA_PATH.exists():
            with open(self.settings.MARKET_DATA_PATH, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                hist_rows = [
                    (
                        r["date"], r["crop"].lower(), r["state"], r["district"],
                        r["market"], float(r["min_price"]), float(r["max_price"]),
                        float(r["modal_price"]), r.get("unit", "INR/quintal"), source_tag,
                    )
                    for r in reader
                ]
            self.executemany(
                """INSERT INTO historical_prices
                   (price_date, crop, state, district, market, min_price, max_price, modal_price, unit, data_source)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                hist_rows,
            )

        shop_count = (self.query_one("SELECT COUNT(*) AS cnt FROM fertilizer_shops") or {}).get("cnt", 0)
        if shop_count == 0 and self.settings.FERTILIZER_SHOPS_PATH.exists():
            shops = json.loads(self.settings.FERTILIZER_SHOPS_PATH.read_text(encoding="utf-8"))
            self.executemany(
                """INSERT INTO fertilizer_shops
                   (shop_name, shop_type, state, district, town_or_village, pincode, address,
                    latitude, longitude, phone, timings, available_fertilizers, supports_organic)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [
                    (
                        s["shop_name"], s["shop_type"], s["state"], s["district"],
                        s["town_or_village"], s["pincode"], s["address"],
                        s["latitude"], s["longitude"], s.get("phone", ""),
                        s.get("timings", "9:00 AM - 6:00 PM (Mon-Sat)"),
                        json.dumps(s.get("available_fertilizers", [])),
                        1 if s.get("supports_organic", True) else 0,
                    )
                    for s in shops
                ],
            )


db_manager = DatabaseManager()
