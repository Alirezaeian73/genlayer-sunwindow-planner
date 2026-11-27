# SunWindowPlanner

SunWindowPlanner records API-provided sunrise, sunset, solar noon, and day length for selected coordinates and a date.

The recorded times are in UTC. This is a daylight-planning utility, not a weather forecast.

## How it works

1. The caller provides latitude, longitude, and a date.
2. The contract requests solar data from the Sunrise-Sunset API.
3. Independent evaluations compare the coordinates, date, solar times, and day length.
4. The contract stores the result, source URL, and response SHA-256 on-chain.

## Possible results

- `RECORDED`: Solar data was retrieved and stored.
- `NO_DATA`: The API did not provide solar event data for the request.
- `SOURCE_UNAVAILABLE`: The API could not be reached.
- `UNCLEAR`: The response could not be reliably interpreted.

## Contract interface

### `record_daylight(latitude, longitude, local_date)`

Fetches and stores solar data. The function returns the record ID.

Example inputs:

    latitude: 50.1109
    longitude: 8.6821
    local_date: 2026-10-29

### `get_record(record_id)`

Returns the stored record as a JSON string.

### `get_record_count()`

Returns the number of stored records.

## Data source

Sunrise-Sunset API:

`https://api.sunrise-sunset.org/json?lat={latitude}&lng={longitude}&date={date}&formatted=0`

The API supplies UTC timestamps. Data availability and precision may vary by location and date.

## Deployment and live check

- Contract address: [`0xa52c9B0069AAA71705B857F5c09C9A6Cc3FAE598`](https://explorer-studio.genlayer.com/address/0xa52c9B0069AAA71705B857F5c09C9A6Cc3FAE598)
- Deployment transaction: [`0x594ff08b05cc2eaff0f28ad21a6c7f2451677b538865c1c61a2827ce668d59f5`](https://explorer-studio.genlayer.com/tx/0x594ff08b05cc2eaff0f28ad21a6c7f2451677b538865c1c61a2827ce668d59f5)
- Live record transaction: [`0x211d1f251434ceb7f9f4a4aca7554562425873276d549219bd68eb484773a137`](https://explorer-studio.genlayer.com/tx/0x211d1f251434ceb7f9f4a4aca7554562425873276d549219bd68eb484773a137)

The live example recorded Frankfurt's sunrise as `2026-10-29T06:10:16+00:00`, sunset as `2026-10-29T16:07:41+00:00`, and day length as `35845` seconds. The record ID is `0`. The source response SHA-256 is `22ba4ffd332b2d1a9d4986951a658bf9804bdde5ea00ae06dada386ad8b4dfd7`.

## Run local tests

    python -m pip install -r requirements-dev.txt
    python -m pytest -q

## Disclaimer

Solar times are API-provided estimates in UTC. They are informational and are not a weather forecast or a guarantee of local conditions.
