"""Standalone script to initialize and seed MySQL tables for Smart Agriculture DSS."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.database import db_manager


def main() -> None:
    db_manager._initialized = False
    db_manager.ensure_initialized()
    status = db_manager.get_status()
    print("Database Status:", status)
    if status["backend"] != "mysql":
        print("Warning: Running on fallback because MySQL failed:", status["error"])
        sys.exit(1)
    print("MySQL schema and seed data verified successfully.")


if __name__ == "__main__":
    main()
