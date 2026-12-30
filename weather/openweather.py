"""Client and parser for the OpenWeather History API.

Endpoint: https://history.openweathermap.org/data/2.5/history/city
"""

from __future__ import annotations

import json
from datetime import datetime, timezone as dt_timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

DEFAULT_BASE_URL = "https://history.openweathermap.org"
HISTORY_PATH = "/data/2.5/history/city"

UNITS = {
    "rainfall_mm": "mm",
    "max_wind_gust_kmh": "km/h",
}


class OpenWeatherError(Exception):
    """Raised when OpenWeather returns an error or an invalid response."""

    def __init__(self, message: str, code: object = None):
        label = f"OpenWeather error {code}: {message}" if code is not None else f"OpenWeather error: {message}"
        super().__init__(label)
        self.message = message
        self.code = code


def local_window_to_unix(start: str | datetime, end: str | datetime, timezone: str) -> tuple[int, int]:
    """Convert a local event window to UTC unix seconds."""
    zone = ZoneInfo(timezone)

    def to_unix(value: str | datetime) -> int:
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if value.tzinfo is None:
            value = value.replace(tzinfo=zone)
        return int(value.timestamp())

    return to_unix(start), to_unix(end)


def _error_from_body(body: bytes, status: int) -> tuple[str, object]:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return f"HTTP {status}", status
    return str(payload.get("message", f"HTTP {status}")), payload.get("cod", status)


class OpenWeatherHistoryClient:
    """Fetch hourly historical observations from OpenWeather."""

    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL, timeout: float = 15):
        if not api_key:
            raise ValueError("OpenWeather API key is required.")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def fetch_hourly(
        self,
        latitude: float,
        longitude: float,
        start: int | None = None,
        end: int | None = None,
        count: int | None = None,
    ) -> dict:
        """Return the raw OpenWeather History API response."""
        if end is None and count is None:
            raise ValueError("Provide end or count.")

        params: dict[str, object] = {
            "lat": latitude,
            "lon": longitude,
            "type": "hour",
            "appid": self.api_key,
        }
        if start is not None:
            params["start"] = int(start)
        if end is not None:
            params["end"] = int(end)
        if count is not None:
            params["cnt"] = int(count)

        request = Request(
            f"{self.base_url}{HISTORY_PATH}?{urlencode(params)}",
            headers={"Accept": "application/json"},
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read()
            exc.close()
            message, code = _error_from_body(body, exc.code)
            raise OpenWeatherError(message, code) from exc
        except URLError as exc:
            raise OpenWeatherError(str(exc.reason)) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OpenWeatherError("Invalid JSON response.") from exc

        if str(raw.get("cod")) != "200":
            raise OpenWeatherError(raw.get("message", "Unknown response."), raw.get("cod"))
        if not isinstance(raw.get("list"), list):
            raise OpenWeatherError("Response has no list.", raw.get("cod"))
        return raw

    def fetch_window(
        self,
        *,
        latitude: float,
        longitude: float,
        timezone: str,
        start: str | datetime,
        end: str | datetime,
        station_id: str,
        station_name: str | None = None,
        metric: str = "rainfall_mm",
    ) -> tuple[dict, dict]:
        """Fetch one local event window and return (raw response, observation)."""
        start_unix, end_unix = local_window_to_unix(start, end, timezone)
        raw = self.fetch_hourly(latitude, longitude, start=start_unix, end=end_unix)
        observation = parse_history_response(
            raw,
            timezone=timezone,
            metric=metric,
            station_id=station_id,
            station_name=station_name,
            latitude=latitude,
            longitude=longitude,
        )
        return raw, observation


def _hourly_value(item: dict, metric: str) -> float | None:
    if metric == "rainfall_mm":
        rain = item.get("rain")
        if not rain:
            return 0.0
        if "1h" in rain:
            return float(rain["1h"])
        # shortcut: rain.3h is a 3-hour total and cannot be split into an hourly value; upgrade if OpenWeather exposes only 3h data.
        return None

    if metric == "max_wind_gust_kmh":
        gust = (item.get("wind") or {}).get("gust")
        if gust is None:
            return None
        return round(float(gust) * 3.6, 2)

    raise ValueError(f"Unsupported metric: {metric}")


def parse_history_response(
    raw: dict,
    *,
    timezone: str,
    metric: str,
    station_id: str,
    station_name: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    """Convert an OpenWeather History API response to a PoC weather observation."""
    if metric not in UNITS:
        raise ValueError(f"Unsupported metric: {metric}")

    zone = ZoneInfo(timezone)
    days: dict[str, list[float | None]] = {}

    for item in raw.get("list", []):
        dt = item.get("dt")
        if dt is None:
            continue
        local = datetime.fromtimestamp(int(dt), tz=dt_timezone.utc).astimezone(zone)
        series = days.setdefault(local.date().isoformat(), [None] * 24)
        series[local.hour] = _hourly_value(item, metric)

    return {
        "stationId": station_id,
        "stationName": station_name or station_id,
        "latitude": latitude,
        "longitude": longitude,
        "timezone": timezone,
        "metric": metric,
        "unit": UNITS[metric],
        "days": days,
    }
