import json
import unittest
from pathlib import Path

from weather.mock_openweather import MockOpenWeatherServer
from weather.openweather import (
    OpenWeatherError,
    OpenWeatherHistoryClient,
    local_window_to_unix,
    parse_history_response,
)

ROOT = Path(__file__).resolve().parents[1]
WEATHER_FIXTURE = ROOT / "fixtures" / "weather.json"
CONTRACT_FIXTURE = ROOT / "fixtures" / "openweather-history-city.json"


class OpenWeatherHistoryTest(unittest.TestCase):
    def test_mock_serves_openweather_shape_and_hourly_rain(self):
        with MockOpenWeatherServer(WEATHER_FIXTURE) as server:
            client = OpenWeatherHistoryClient("test-key", base_url=server.base_url)
            start, end = local_window_to_unix(
                "2026-06-14T14:00:00", "2026-06-14T23:00:00", "Europe/Rome"
            )
            raw = client.fetch_hourly(45.808, 9.085, start=start, end=end)

        self.assertEqual(set(raw), {"message", "cod", "city_id", "calctime", "cnt", "list"})
        self.assertEqual(raw["cod"], "200")
        self.assertIsInstance(raw["city_id"], int)
        self.assertEqual(raw["cnt"], 9)
        self.assertEqual(raw["list"][0]["dt"], start)
        self.assertEqual(raw["list"][0]["rain"], {"1h": 0.5})
        self.assertEqual(raw["list"][1]["rain"], {"1h": 1.0})

        observation = parse_history_response(
            raw,
            timezone="Europe/Rome",
            metric="rainfall_mm",
            station_id="IT-COMO-01",
            station_name="Como Lago",
            latitude=45.808,
            longitude=9.085,
        )
        series = observation["days"]["2026-06-14"]
        self.assertEqual(len(series), 24)
        self.assertIsNone(series[13])
        self.assertAlmostEqual(sum(series[14:23]), 18.6)

    def test_mock_keeps_missing_hours_as_gaps(self):
        with MockOpenWeatherServer(WEATHER_FIXTURE) as server:
            client = OpenWeatherHistoryClient("test-key", base_url=server.base_url)
            start, end = local_window_to_unix(
                "2026-06-28T14:00:00", "2026-06-28T23:00:00", "Europe/Lisbon"
            )
            raw = client.fetch_hourly(41.24, -8.68, start=start, end=end)

        observation = parse_history_response(
            raw,
            timezone="Europe/Lisbon",
            metric="rainfall_mm",
            station_id="PT-PORTO-01",
        )
        series = observation["days"]["2026-06-28"]
        self.assertEqual(series[15:18], [2.0, 3.0, 2.0])
        self.assertEqual(series[18:22], [None, None, None, None])
        self.assertEqual(series[22], 0.0)

    def test_mock_serves_wind_gust_in_kmh(self):
        with MockOpenWeatherServer(WEATHER_FIXTURE) as server:
            client = OpenWeatherHistoryClient("test-key", base_url=server.base_url)
            raw, observation = client.fetch_window(
                latitude=45.725,
                longitude=5.08,
                timezone="Europe/Paris",
                start="2026-06-14T10:00:00",
                end="2026-06-14T23:00:00",
                station_id="FR-LYON-01",
                metric="max_wind_gust_kmh",
            )

        self.assertEqual(raw["cnt"], 13)
        series = observation["days"]["2026-06-14"]
        self.assertEqual(max(value for value in series[10:23] if value is not None), 67.0)

    def test_parser_handles_missing_rain_and_three_hour_rain(self):
        with CONTRACT_FIXTURE.open(encoding="utf-8") as handle:
            raw = json.load(handle)

        observation = parse_history_response(
            raw,
            timezone="Europe/Rome",
            metric="rainfall_mm",
            station_id="IT-COMO-01",
        )
        series = observation["days"]["2026-06-14"]
        self.assertEqual(series[14], 0.5)
        self.assertEqual(series[15], 0.0)
        self.assertIsNone(series[16])

    def test_mock_rejects_bad_key(self):
        with MockOpenWeatherServer(WEATHER_FIXTURE, api_key="good-key") as server:
            client = OpenWeatherHistoryClient("bad-key", base_url=server.base_url)
            with self.assertRaises(OpenWeatherError) as error:
                client.fetch_hourly(45.808, 9.085, count=1)

        self.assertEqual(str(error.exception.code), "401")

    def test_mock_rejects_bad_type_and_unknown_location(self):
        with MockOpenWeatherServer(WEATHER_FIXTURE) as server:
            import urllib.error
            import urllib.request

            with self.assertRaises(urllib.error.HTTPError) as bad_type:
                urllib.request.urlopen(
                    f"{server.base_url}/data/2.5/history/city?lat=45.808&lon=9.085&type=daily&appid=test"
                )
            with self.assertRaises(urllib.error.HTTPError) as unknown:
                urllib.request.urlopen(
                    f"{server.base_url}/data/2.5/history/city?lat=0&lon=0&type=hour&appid=test"
                )

        self.assertEqual(bad_type.exception.code, 400)
        self.assertEqual(unknown.exception.code, 404)
        bad_type.exception.close()
        unknown.exception.close()

    def test_mock_honors_cnt(self):
        with MockOpenWeatherServer(WEATHER_FIXTURE) as server:
            client = OpenWeatherHistoryClient("test-key", base_url=server.base_url)
            raw = client.fetch_hourly(45.808, 9.085, count=3)

        self.assertEqual(raw["cnt"], 3)
        self.assertEqual(len(raw["list"]), 3)
        self.assertEqual([item["dt"] for item in raw["list"]], sorted(item["dt"] for item in raw["list"]))


if __name__ == "__main__":
    unittest.main()
