# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import hashlib
import json
import re


MAX_RESPONSE_LENGTH = 12000


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _clean_coordinate(value: str, axis: str) -> str:
    if not isinstance(value, str):
        raise gl.vm.UserError(axis + " must be text")

    coordinate = value.strip()
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{1,6})?", coordinate) is None:
        raise gl.vm.UserError(
            axis + " must be a decimal coordinate with up to six places"
        )

    numeric = float(coordinate)
    limit = 90 if axis == "Latitude" else 180
    if numeric < -limit or numeric > limit:
        raise gl.vm.UserError(axis + " is outside the valid range")

    normalized = format(numeric, ".6f").rstrip("0").rstrip(".")
    if normalized in ("", "-0"):
        normalized = "0"
    return normalized


def _clean_date(value: str) -> str:
    if not isinstance(value, str):
        raise gl.vm.UserError("Date must be text in YYYY-MM-DD format")

    date_text = value.strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", date_text)
    if match is None:
        raise gl.vm.UserError("Use date format YYYY-MM-DD")

    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3))

    if year < 2000 or year > 2100 or month < 1 or month > 12:
        raise gl.vm.UserError("Date is outside the supported range")

    days_in_month = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    maximum_day = days_in_month[month - 1]
    leap_year = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)

    if month == 2 and leap_year:
        maximum_day = 29
    if day < 1 or day > maximum_day:
        raise gl.vm.UserError("Date is not a valid calendar date")

    return date_text


def _is_utc_timestamp(value) -> bool:
    return (
        isinstance(value, str)
        and re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00",
            value,
        )
        is not None
    )


def _extract_sun_data(
    payload_text: str,
    latitude: str,
    longitude: str,
    local_date: str,
):
    if (
        not isinstance(payload_text, str)
        or not payload_text.strip()
        or len(payload_text) > MAX_RESPONSE_LENGTH
    ):
        return None

    try:
        payload = json.loads(payload_text)
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None

    if payload.get("status") != "OK":
        return {
            "status": "NO_DATA",
            "latitude": latitude,
            "longitude": longitude,
            "requested_date": local_date,
        }

    results = payload.get("results")
    if not isinstance(results, dict):
        return None

    sunrise = results.get("sunrise")
    sunset = results.get("sunset")
    solar_noon = results.get("solar_noon")
    day_length = results.get("day_length")
    timezone = payload.get("tzid")

    if not all(isinstance(value, str) for value in (sunrise, sunset, solar_noon)):
        return None

    if sunrise in ("", "-") or sunset in ("", "-") or solar_noon in ("", "-"):
        return {
            "status": "NO_DATA",
            "latitude": latitude,
            "longitude": longitude,
            "requested_date": local_date,
        }

    if not all(
        _is_utc_timestamp(value)
        and value[:10] == local_date
        for value in (sunrise, sunset, solar_noon)
    ):
        return None

    if (
        isinstance(day_length, bool)
        or not isinstance(day_length, int)
        or day_length < 0
        or day_length > 86400
    ):
        return None

    if timezone != "UTC":
        return None

    return {
        "status": "OK",
        "latitude": latitude,
        "longitude": longitude,
        "requested_date": local_date,
        "sunrise_utc": sunrise,
        "sunset_utc": sunset,
        "solar_noon_utc": solar_noon,
        "day_length_seconds": day_length,
        "timezone": "UTC",
    }


class SunWindowPlanner(gl.Contract):
    record_count: u256
    records: TreeMap[u256, str]

    def __init__(self):
        self.record_count = 0
        self.records = TreeMap()

    @gl.public.write
    def record_daylight(
        self,
        latitude: str,
        longitude: str,
        local_date: str,
    ) -> u256:
        latitude = _clean_coordinate(latitude, "Latitude")
        longitude = _clean_coordinate(longitude, "Longitude")
        local_date = _clean_date(local_date)

        source_url = (
            "https://api.sunrise-sunset.org/json?lat="
            + latitude
            + "&lng="
            + longitude
            + "&date="
            + local_date
            + "&formatted=0"
        )

        def evaluate_source() -> str:
            try:
                response = gl.nondet.web.get(source_url)
                response_text = response.body.decode("utf-8")
            except Exception:
                return _json({"status": "SOURCE_UNAVAILABLE"})

            result = _extract_sun_data(
                response_text,
                latitude,
                longitude,
                local_date,
            )
            if result is None:
                return _json({"status": "EXTRACTION_UNCLEAR"})

            result["source_sha256"] = hashlib.sha256(
                response_text.encode("utf-8")
            ).hexdigest()

            return _json(result)

        principle = (
            "Independently inspect the returned Sunrise-Sunset API JSON. Both "
            "results must agree on status. For status OK, require exact agreement "
            "on latitude, longitude, requested date, sunrise UTC, sunset UTC, "
            "solar noon UTC, day length in seconds, and timezone. For NO_DATA, "
            "require agreement on latitude, longitude, and requested date. Ignore "
            "response hash differences only when all required data fields agree. "
            "Do not infer or invent solar times."
        )

        consensus_output = gl.eq_principle.prompt_comparative(
            evaluate_source,
            principle=principle,
        )

        try:
            if isinstance(consensus_output, str):
                observed = json.loads(consensus_output)
            elif isinstance(consensus_output, dict):
                observed = consensus_output
            else:
                observed = {"status": "EXTRACTION_UNCLEAR"}
        except Exception:
            observed = {"status": "EXTRACTION_UNCLEAR"}

        status = "UNCLEAR"
        sunrise = ""
        sunset = ""
        solar_noon = ""
        day_length_seconds = None
        source_sha256 = ""

        if isinstance(observed, dict):
            observed_status = observed.get("status")

            if observed_status == "SOURCE_UNAVAILABLE":
                status = "SOURCE_UNAVAILABLE"

            elif (
                observed_status == "NO_DATA"
                and observed.get("latitude") == latitude
                and observed.get("longitude") == longitude
                and observed.get("requested_date") == local_date
            ):
                status = "NO_DATA"
                source_sha256 = observed.get("source_sha256", "")

            elif (
                observed_status == "OK"
                and observed.get("latitude") == latitude
                and observed.get("longitude") == longitude
                and observed.get("requested_date") == local_date
                and observed.get("timezone") == "UTC"
                and _is_utc_timestamp(observed.get("sunrise_utc"))
                and _is_utc_timestamp(observed.get("sunset_utc"))
                and _is_utc_timestamp(observed.get("solar_noon_utc"))
                and isinstance(observed.get("day_length_seconds"), int)
                and not isinstance(observed.get("day_length_seconds"), bool)
                and 0 <= observed.get("day_length_seconds") <= 86400
            ):
                status = "RECORDED"
                sunrise = observed.get("sunrise_utc", "")
                sunset = observed.get("sunset_utc", "")
                solar_noon = observed.get("solar_noon_utc", "")
                day_length_seconds = observed.get("day_length_seconds")
                source_sha256 = observed.get("source_sha256", "")

        record_id = self.record_count
        record = {
            "id": int(record_id),
            "status": status,
            "latitude": latitude,
            "longitude": longitude,
            "requested_date": local_date,
            "sunrise_utc": sunrise,
            "sunset_utc": sunset,
            "solar_noon_utc": solar_noon,
            "day_length_seconds": day_length_seconds,
            "timezone": "UTC",
            "source_name": "Sunrise-Sunset API",
            "source_url": source_url,
            "source_sha256": source_sha256,
            "notice": (
                "These are API-provided solar times in UTC, not a weather forecast. "
                "Data availability and precision may vary by location and date. "
                "This record is informational."
            ),
        }

        self.records[record_id] = _json(record)
        self.record_count += 1
        return record_id

    @gl.public.view
    def get_record(self, record_id: u256) -> str:
        return self.records.get(record_id, "")

    @gl.public.view
    def get_record_count(self) -> u256:
        return self.record_count
