"""Mock OpenWeather History API server backed by fixtures/weather.json.

Run:
    python3 -m weather.mock_openweather --port 8787
"""

from __future__ import annotations

import argparse
import json
import math
import threading
import zlib
from datetime import datetime, timezone as dt_timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

DEFAULT_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "weather.json"
ENDPOINT = "/data/2.5/history/city"
MAX_DISTANCE_KM = 100.0


def load_stations(fixture_path: Path) -> list[dict]:
    with Path(fixture_path).open(encoding="utf-8") as handle:
        return json.load(handle)["stations"]


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius_km * math.asin(math.sqrt(a))


def _nearest_station(stations: list[dict], latitude: float, longitude: float) -> dict | None:
    best: tuple[float, dict] | None = None
    for station in stations:
        distance = _distance_km(latitude, longitude, station["latitude"], station["longitude"])
        if distance <= MAX_DISTANCE_KM and (best is None or distance < best[0]):
            best = (distance, station)
    return best[1] if best else None


def _city_id(station: dict) -> int:
    return zlib.crc32(station["stationId"].encode("utf-8")) & 0x7FFFFFFF


def _entry(local_dt: datetime, station: dict, value: float) -> dict:
    night = local_dt.hour < 6 or local_dt.hour >= 20
    item = {
        "dt": int(local_dt.timestamp()),
        "main": {
            "temp": 285.0,
            "temp_min": 284.0,
            "temp_max": 286.0,
            "pressure": 1013,
            "sea_level": 1015,
            "grnd_level": 1013,
            "humidity": 75,
        },
        "wind": {"speed": 3.0, "deg": 180},
        "clouds": {"all": 0},
        "weather": [
            {
                "id": 800,
                "main": "Clear",
                "description": "clear sky",
                "icon": "01n" if night else "01d",
            }
        ],
    }

    if station["metric"] == "rainfall_mm":
        if value > 0:
            item["clouds"]["all"] = 90
            item["weather"] = [
                {
                    "id": 500,
                    "main": "Rain",
                    "description": "light rain",
                    "icon": "10n" if night else "10d",
                }
            ]
            item["rain"] = {"1h": value}
    elif station["metric"] == "max_wind_gust_kmh":
        speed_mps = round(value / 3.6, 2)
        item["wind"] = {"speed": speed_mps, "gust": speed_mps, "deg": 180}
        item["clouds"]["all"] = 40

    return item


def build_history_response(
    stations: list[dict],
    latitude: float,
    longitude: float,
    start: int | None = None,
    end: int | None = None,
    count: int | None = None,
) -> dict | None:
    station = _nearest_station(stations, latitude, longitude)
    if station is None:
        return None

    zone = ZoneInfo(station["timezone"])
    items = []
    for day, values in sorted(station["days"].items()):
        for hour, value in enumerate(values):
            if value is None:
                continue
            local_dt = datetime.fromisoformat(day).replace(hour=hour, tzinfo=zone)
            dt = int(local_dt.astimezone(dt_timezone.utc).timestamp())
            if start is not None and dt < start:
                continue
            if end is not None and dt >= end:
                continue
            items.append(_entry(local_dt, station, float(value)))

    items.sort(key=lambda item: item["dt"])
    if count is not None:
        items = items[: max(count, 0)]

    return {
        "message": "",
        "cod": "200",
        "city_id": _city_id(station),
        "calctime": 0.0,
        "cnt": len(items),
        "list": items,
    }


class OpenWeatherMockHandler(BaseHTTPRequestHandler):
    stations: list[dict] = []
    expected_api_key: str | None = None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != ENDPOINT:
            self._send(404, {"cod": "404", "message": "Not found"})
            return

        params = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        appid = params.get("appid")
        if not appid or (self.expected_api_key and appid != self.expected_api_key):
            self._send(
                401,
                {
                    "cod": 401,
                    "message": "Invalid API key. Please see https://openweathermap.org/faq#error401 for more info.",
                },
            )
            return

        if params.get("type") != "hour":
            self._send(400, {"cod": "400", "message": "Invalid type. Use type=hour."})
            return

        try:
            latitude = float(params["lat"])
            longitude = float(params["lon"])
        except (KeyError, ValueError):
            self._send(400, {"cod": "400", "message": "lat and lon are required."})
            return

        try:
            start = int(params["start"]) if "start" in params else None
            end = int(params["end"]) if "end" in params else None
            count = int(params["cnt"]) if "cnt" in params else None
        except ValueError:
            self._send(400, {"cod": "400", "message": "start, end, and cnt must be integers."})
            return

        response = build_history_response(
            self.stations,
            latitude,
            longitude,
            start=start,
            end=end,
            count=count,
        )
        if response is None:
            self._send(404, {"cod": "404", "message": "city not found"})
            return
        self._send(200, response)

    def log_message(self, format: str, *args: object) -> None:
        return

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class MockOpenWeatherServer:
    """In-process mock HTTP server for tests and local runs."""

    def __init__(
        self,
        fixture_path: Path = DEFAULT_FIXTURE,
        host: str = "127.0.0.1",
        port: int = 0,
        api_key: str | None = None,
    ):
        self.stations = load_stations(fixture_path)
        self.api_key = api_key
        handler = type(
            "Handler",
            (OpenWeatherMockHandler,),
            {"stations": self.stations, "expected_api_key": api_key},
        )
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.host, self.port = self.httpd.server_address[:2]
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> "MockOpenWeatherServer":
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._thread is not None:
            self.httpd.shutdown()
            self._thread.join(timeout=5)
            self._thread = None
        self.httpd.server_close()

    def __enter__(self) -> "MockOpenWeatherServer":
        return self.start()

    def __exit__(self, *exc_info: object) -> None:
        self.stop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the mock OpenWeather History API server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument(
        "--api-key",
        default=None,
        help="Require this appid value. Default: accept any non-empty key.",
    )
    args = parser.parse_args(argv)

    server = MockOpenWeatherServer(args.fixture, args.host, args.port, args.api_key)
    print(f"Mock OpenWeather History API on {server.base_url}", flush=True)
    try:
        server.httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.httpd.server_close()


if __name__ == "__main__":
    main()
