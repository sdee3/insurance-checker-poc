# Weather provider

The PoC uses one weather provider interface with three sources: synthetic fixtures, the OpenWeather History API, and a local mock that follows the OpenWeather API.

## OpenWeather History API

The adapter calls the hourly city history endpoint:

```text
GET https://history.openweathermap.org/data/2.5/history/city
  ?lat={lat}&lon={lon}&type=hour&start={unix}&end={unix}&appid={API key}
```

`start` and `end` are UTC unix seconds. The adapter converts a policy event window from the event time zone to UTC before the call. It returns the raw OpenWeather response for the S3 weather cache and a PoC weather observation with 24 hourly slots for each local day.

The API key comes from configuration. On AWS, read it from the secret named by `WEATHER_API_KEY_SECRET_ARN`. Do not put the key in Terraform variables, state, fixtures, or the repository. For local runs, pass the key through the environment or a local secret only.

## Response mapping

| OpenWeather field | PoC value |
| --- | --- |
| `dt` | UTC unix time. Convert to the event time zone to pick the local day and hour. |
| `rain.1h` | Hourly rainfall in mm. |
| `rain` omitted | `0.0` mm. OpenWeather omits the field when no rain occurred. |
| `rain.3h` only | Missing hourly value. The adapter does not split a 3-hour total. |
| `wind.gust` | Gust in m/s. The adapter converts to km/h. Absent value is a gap. |
| Missing list entry or `dt` | Missing hourly value. The adapter writes `null` in the day array. |

The PoC weather task sends a gap to an analyst with `weather_data_incomplete`. A missing hourly value never becomes zero.

The OpenWeather History API documents `wind.speed` and `wind.deg`. It does not document `wind.gust` on this endpoint. Confirm the response fields with the live key before the pilot. If the response has no gust field, wind-gust coverages cannot be verified from this endpoint.

## Mock API

`weather/mock_openweather.py` serves the same endpoint and object shape from `fixtures/weather.json`. The response has `message`, `cod`, `city_id`, `calctime`, `cnt`, and `list` with `main`, `wind`, `clouds`, `weather`, optional `rain`, and `dt`.

Start the mock:

```bash
python3 -m weather.mock_openweather --port 8787
```

Call it with a local window for the Lake Como station:

```bash
curl "http://127.0.0.1:8787/data/2.5/history/city?lat=45.808&lon=9.085&type=hour&start=1781438400&end=1781470800&appid=test-key"
```

The mock accepts any non-empty `appid` by default. Pass `--api-key <value>` to require one value. It returns OpenWeather error shapes with HTTP 400, 401, and 404 on bad requests, bad keys, and unknown locations.

Set `WEATHER_PROVIDER=mock` and `WEATHER_API_BASE_URL=http://127.0.0.1:8787` for a local service run. Set `WEATHER_PROVIDER=openweather` and `WEATHER_API_BASE_URL=https://history.openweathermap.org` for the live API.

## Client usage

```python
from weather.openweather import OpenWeatherHistoryClient

client = OpenWeatherHistoryClient(api_key)
raw, observation = client.fetch_window(
    latitude=45.808,
    longitude=9.085,
    timezone="Europe/Rome",
    start="2026-06-14T14:00:00",
    end="2026-06-14T23:00:00",
    station_id="IT-COMO-01",
    station_name="Como Lago",
    metric="rainfall_mm",
)
```

Use `parse_history_response` to convert a stored raw response into a PoC observation without another API call.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests start the mock on a local port. They cover request filtering, the response shape, time-zone conversion, hourly rain sums, missing hours, wind gust conversion, and OpenWeather error responses.
