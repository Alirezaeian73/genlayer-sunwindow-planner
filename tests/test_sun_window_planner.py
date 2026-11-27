import importlib.util
import json
import sys
import types
from pathlib import Path


class _Decorators:
    @staticmethod
    def write(function):
        return function

    @staticmethod
    def view(function):
        return function


class _UserError(Exception):
    pass


_fake_genlayer = types.ModuleType("genlayer")
_fake_genlayer.gl = types.SimpleNamespace(
    Contract=object,
    public=_Decorators(),
    vm=types.SimpleNamespace(UserError=_UserError),
)
_fake_genlayer.u256 = int
_fake_genlayer.TreeMap = dict

_contract_path = (
    Path(__file__).resolve().parents[1]
    / "contracts"
    / "sun_window_planner.py"
)

_previous_genlayer = sys.modules.get("genlayer")
sys.modules["genlayer"] = _fake_genlayer

try:
    _spec = importlib.util.spec_from_file_location(
        "sun_window_planner_under_test",
        _contract_path,
    )
    _contract = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_contract)
finally:
    if _previous_genlayer is None:
        sys.modules.pop("genlayer", None)
    else:
        sys.modules["genlayer"] = _previous_genlayer


def _sun_response():
    return json.dumps({
        "results": {
            "sunrise": "2026-10-29T06:10:16+00:00",
            "sunset": "2026-10-29T16:07:41+00:00",
            "solar_noon": "2026-10-29T11:08:59+00:00",
            "day_length": 35845,
        },
        "status": "OK",
        "tzid": "UTC",
    })


def test_clean_coordinate_trims_and_normalizes():
    assert _contract._clean_coordinate(" 50.110900 ", "Latitude") == "50.1109"
    assert _contract._clean_coordinate("-0.000", "Longitude") == "0"


def test_clean_coordinate_rejects_invalid_values():
    for value, axis in (
        ("91", "Latitude"),
        ("181", "Longitude"),
        ("50.1234567", "Latitude"),
        ("north", "Latitude"),
        ("", "Longitude"),
    ):
        try:
            _contract._clean_coordinate(value, axis)
        except _UserError:
            pass
        else:
            raise AssertionError(
                f"Expected invalid {axis.lower()} to be rejected: {value!r}"
            )


def test_clean_date_accepts_valid_leap_day():
    assert _contract._clean_date("2024-02-29") == "2024-02-29"


def test_clean_date_rejects_invalid_dates():
    for value in ("2023-02-29", "2025-13-01", "2025-04-31", "2025/10/29"):
        try:
            _contract._clean_date(value)
        except _UserError:
            pass
        else:
            raise AssertionError(f"Expected invalid date to be rejected: {value!r}")


def test_extract_sun_data_reads_valid_response():
    result = _contract._extract_sun_data(
        _sun_response(),
        "50.1109",
        "8.6821",
        "2026-10-29",
    )

    assert result == {
        "status": "OK",
        "latitude": "50.1109",
        "longitude": "8.6821",
        "requested_date": "2026-10-29",
        "sunrise_utc": "2026-10-29T06:10:16+00:00",
        "sunset_utc": "2026-10-29T16:07:41+00:00",
        "solar_noon_utc": "2026-10-29T11:08:59+00:00",
        "day_length_seconds": 35845,
        "timezone": "UTC",
    }


def test_extract_sun_data_reports_api_non_ok_status():
    result = _contract._extract_sun_data(
        json.dumps({"status": "INVALID_REQUEST"}),
        "50.1109",
        "8.6821",
        "2026-10-29",
    )

    assert result == {
        "status": "NO_DATA",
        "latitude": "50.1109",
        "longitude": "8.6821",
        "requested_date": "2026-10-29",
    }


def test_extract_sun_data_reports_missing_solar_events():
    payload = {
        "results": {
            "sunrise": "-",
            "sunset": "-",
            "solar_noon": "-",
            "day_length": 0,
        },
        "status": "OK",
        "tzid": "UTC",
    }

    result = _contract._extract_sun_data(
        json.dumps(payload),
        "50.1109",
        "8.6821",
        "2026-10-29",
    )

    assert result["status"] == "NO_DATA"


def test_extract_sun_data_rejects_malformed_json():
    assert _contract._extract_sun_data(
        "{not valid json",
        "50.1109",
        "8.6821",
        "2026-10-29",
    ) is None


def test_extract_sun_data_rejects_timestamp_for_different_date():
    assert _contract._extract_sun_data(
        _sun_response(),
        "50.1109",
        "8.6821",
        "2026-10-30",
    ) is None


def test_extract_sun_data_rejects_invalid_day_length():
    payload = json.loads(_sun_response())
    payload["results"]["day_length"] = 86401

    assert _contract._extract_sun_data(
        json.dumps(payload),
        "50.1109",
        "8.6821",
        "2026-10-29",
    ) is None


def test_extract_sun_data_rejects_oversized_response():
    assert _contract._extract_sun_data(
        "x" * 12001,
        "50.1109",
        "8.6821",
        "2026-10-29",
    ) is None
