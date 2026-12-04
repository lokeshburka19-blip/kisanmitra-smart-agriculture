import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from app.db.repository import agri_repository


DISTRICT_CSV = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "agricultural"
    / "indian_districts.csv"
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the distance in kilometers between two GPS coordinates."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1)
        * math.cos(phi2)
        * math.sin(delta_lambda / 2.0) ** 2
    )
    return round(
        2.0 * radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)),
        1,
    )


def read_district_rows() -> List[Tuple[str, str]]:
    """Read state and district names from the downloaded districts CSV."""
    if not DISTRICT_CSV.is_file():
        raise FileNotFoundError(
            f"District CSV not found. Save it here: {DISTRICT_CSV}"
        )

    with DISTRICT_CSV.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        reader = csv.DictReader(csv_file)

        if not reader.fieldnames:
            raise ValueError("The district CSV has no header row.")

        def normalize(value: str) -> str:
            return "".join(
                character.lower()
                for character in value
                if character.isalnum()
            )

        columns = {
            normalize(column): column
            for column in reader.fieldnames
            if column
        }

        state_column = next(
            (
                columns[name]
                for name in (
                    "statenameenglish",
                    "statename",
                    "state",
                    "statenameen",
                )
                if name in columns
            ),
            None,
        )
        district_column = next(
            (
                columns[name]
                for name in (
                    "districtnameenglish",
                    "districtname",
                    "district",
                    "districtnameen",
                )
                if name in columns
            ),
            None,
        )

        if not state_column or not district_column:
            raise ValueError(
                "Could not find state and district columns in the CSV. "
                f"CSV columns: {reader.fieldnames}"
            )

        rows = []
        for row in reader:
            state_name = (row.get(state_column) or "").strip()
            district_name = (row.get(district_column) or "").strip()

            if state_name and district_name:
                rows.append((state_name, district_name))

        return rows


class LocationService:
    """Resolves GPS locations and provides state and district lists."""

    def list_states(self) -> List[str]:
        states = {state for state, _district in read_district_rows()}
        return sorted(states, key=str.casefold)

    def list_districts(self, state: Optional[str] = None) -> List[str]:
        rows = read_district_rows()

        if state:
            rows = [
                (state_name, district_name)
                for state_name, district_name in rows
                if state_name.casefold() == state.strip().casefold()
            ]

        districts = {district for _state, district in rows}
        return sorted(districts, key=str.casefold)

    def list_locations(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        return agri_repository.get_locations(
            state=state,
            district=district,
        )

    def resolve(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
        village_or_pin: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> Dict[str, Any]:
        # Use coordinates supplied by the browser's location button.
        if latitude is not None and longitude is not None:
            try:
                response = requests.get(
                    "https://nominatim.openstreetmap.org/reverse",
                    params={
                        "format": "jsonv2",
                        "lat": latitude,
                        "lon": longitude,
                        "addressdetails": 1,
                        "zoom": 10,
                    },
                    headers={"User-Agent": "KisanMitraDSS/1.0"},
                    timeout=8,
                )
                response.raise_for_status()

                result = response.json()
                address = (
                    result.get("address", {})
                    if isinstance(result, dict)
                    else {}
                )

                if address:
                    town = (
                        address.get("city")
                        or address.get("town")
                        or address.get("village")
                        or address.get("municipality")
                        or address.get("suburb")
                        or "Current Location"
                    )
                    district_name = (
                        address.get("state_district")
                        or address.get("county")
                        or address.get("city_district")
                        or town
                    )

                    return {
                        "state": address.get("state") or state or "India",
                        "district": district_name,
                        "town_or_village": town,
                        "pincode": address.get("postcode") or "",
                        "latitude": float(latitude),
                        "longitude": float(longitude),
                        "typical_soil_type": "loamy",
                        "resolution_method": (
                            "GPS coordinates "
                            "(OpenStreetMap reverse geocoding)"
                        ),
                    }

            except (requests.RequestException, ValueError):
                # If the online lookup fails, use the local fallback below.
                pass

            # Local fallback: use the closest project location, if available.
            all_locations = agri_repository.get_locations()
            nearest = None
            nearest_distance = float("inf")

            for location in all_locations:
                distance = haversine_km(
                    latitude,
                    longitude,
                    float(location["latitude"]),
                    float(location["longitude"]),
                )
                if distance < nearest_distance:
                    nearest_distance = distance
                    nearest = location

            if nearest:
                return {
                    "state": nearest.get("state") or state or "India",
                    "district": nearest.get("district") or district or "Current GPS Area",
                    "town_or_village": nearest.get("town_or_village") or "Current Location",
                    "pincode": nearest.get("pincode") or "",
                    "latitude": float(latitude),
                    "longitude": float(longitude),
                    "typical_soil_type": nearest.get(
                        "typical_soil_type", "loamy"
                    ),
                    "resolution_method": (
                        f"GPS coordinates "
                        f"(nearest local center: {nearest_distance} km)"
                    ),
                }

            return {
                "state": state or "India",
                "district": district or "Current GPS Area",
                "town_or_village": "Current Location",
                "pincode": "",
                "latitude": float(latitude),
                "longitude": float(longitude),
                "typical_soil_type": "loamy",
                "resolution_method": "GPS coordinates",
            }

        # Look up a PIN code or town name in the project's location database.
        if village_or_pin:
            match = agri_repository.find_location_by_pin_or_town(village_or_pin)
            if match:
                return {
                    "state": match["state"],
                    "district": match["district"],
                    "town_or_village": match["town_or_village"],
                    "pincode": match["pincode"],
                    "latitude": float(match["latitude"]),
                    "longitude": float(match["longitude"]),
                    "typical_soil_type": match.get(
                        "typical_soil_type", "loamy"
                    ),
                    "resolution_method": "Village / Town / PIN code match",
                }

        # Look up the selected district and state in the location database.
        if district:
            locations = agri_repository.get_locations(
                state=state,
                district=district,
            )
            if locations:
                location = locations[0]
                return {
                    "state": location["state"],
                    "district": location["district"],
                    "town_or_village": location["town_or_village"],
                    "pincode": location["pincode"],
                    "latitude": float(location["latitude"]),
                    "longitude": float(location["longitude"]),
                    "typical_soil_type": location.get(
                        "typical_soil_type", "loamy"
                    ),
                    "resolution_method": "District selection",
                }

        # Use the first project location for the selected state.
        if state:
            locations = agri_repository.get_locations(state=state)
            if locations:
                location = locations[0]
                return {
                    "state": location["state"],
                    "district": location["district"],
                    "town_or_village": location["town_or_village"],
                    "pincode": location["pincode"],
                    "latitude": float(location["latitude"]),
                    "longitude": float(location["longitude"]),
                    "typical_soil_type": location.get(
                        "typical_soil_type", "loamy"
                    ),
                    "resolution_method": "State center",
                }

        # Default to the first location in the project database.
        locations = agri_repository.get_locations()
        if locations:
            location = locations[0]
            return {
                "state": location["state"],
                "district": location["district"],
                "town_or_village": location["town_or_village"],
                "pincode": location["pincode"],
                "latitude": float(location["latitude"]),
                "longitude": float(location["longitude"]),
                "typical_soil_type": location.get(
                    "typical_soil_type", "loamy"
                ),
                "resolution_method": (
                    "Default location "
                    "(select your state/district or use GPS)"
                ),
            }

        return {
            "state": "Andhra Pradesh",
            "district": "Kurnool",
            "town_or_village": "Kurnool",
            "pincode": "518001",
            "latitude": 15.8281,
            "longitude": 78.0373,
            "typical_soil_type": "black",
            "resolution_method": "Default coordinates",
        }


location_service = LocationService()