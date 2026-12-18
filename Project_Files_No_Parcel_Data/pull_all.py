"""
Download daily PM2.5 averages from PurpleAir and AirNow
The API keys go in a file called .env next to this script
I will try to upload my keys into the github folder, I'm not particularly attached to them

I am aware that is probably not best practice
"""
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from dotenv import load_dotenv


# Settings
# These can be adjusted

# Days to download, as "YYYY-MM-DD". None will default to yesterday
# This can pull data for multiple days, and it will be one large csv at the end
# interpolate_all.py can then seperate out the different days and do its analysis on each seperately
START_DAY = None
END_DAY = None

# Bounding box roughly around Minneapolis city limits. Could be edited for a different city
WEST, SOUTH, EAST, NORTH = -93.45, 44.80, -93.08, 45.15

# A sensor needs at least 18 of 24 hourly readings for its daily average to count. Can be adjusted
MIN_HOURS = 18

# Chosen Time Zone
MINNEAPOLIS_TIME = ZoneInfo("America/Chicago")

DATA_FOLDER = Path(__file__).parent / "data"

# Read the API keys from the .env file.
# I'm going to upload my .env file
load_dotenv(Path(__file__).parent / ".env")
AIRNOW_KEY = os.environ["AIRNOW_API_KEY"]
PURPLEAIR_KEY = os.environ["PURPLEAIR_API_KEY"]


# AirNow

def get_airnow_hourly(day_start, day_end):
    #Return one row per monitor per hour for one day
    response = requests.get("https://www.airnowapi.org/aq/data/", params={
        "startDate": day_start.strftime("%Y-%m-%dT%H"),     # first hour (UTC)
        "endDate": (day_end - timedelta(hours=1)).strftime("%Y-%m-%dT%H"),  # last hour
        "parameters": "PM25",
        "BBOX": f"{WEST},{SOUTH},{EAST},{NORTH}",
        "dataType": "C",        # concentrations, not AQI
        "monitorType": 0,       # permanent monitors only
        "verbose": 1,           # include site names
        "format": "application/json",
        "API_KEY": AIRNOW_KEY,
    })
    if response.status_code != 200:
        raise SystemExit(f"AirNow error {response.status_code}: {response.text[:200]}")
    data = pd.DataFrame(response.json())
    if data.empty:
        return data

    data = data[data["Value"] >= 0]          # Negative numbers are missing data
    return pd.DataFrame({
        "site_id": "AN_" + data["FullAQSCode"].astype(str),
        "site_name": data["SiteName"],
        "latitude": data["Latitude"],
        "longitude": data["Longitude"],
        "time": pd.to_datetime(data["UTC"], utc=True),
        "pm25": data["Value"],
    })


#PurpleAir
#They make you pull by sensorID, so first we need to check for sensors that are within the bounding box and find their IDs
def get_purpleair_sensors():
    response = requests.get("https://api.purpleair.com/v1/sensors",
        headers={"X-API-Key": PURPLEAIR_KEY},
        params={
            "fields": "name,latitude,longitude,last_seen",
            "location_type": 0,         # 0 = outdoor sensors
            "nwlng": WEST, "nwlat": NORTH, "selng": EAST, "selat": SOUTH,
            "max_age": 0,               # include sensors that are offline now
        })
    response.raise_for_status()
    result = response.json()
    return pd.DataFrame(result["data"], columns=result["fields"])

# Pull hourly data for each sensor
def get_purpleair_hourly(sensor, day_start, day_end):
    response = requests.get(
        f"https://api.purpleair.com/v1/sensors/{sensor.sensor_index}/history",
        headers={"X-API-Key": PURPLEAIR_KEY},
        params={
            "start_timestamp": int(day_start.timestamp()),
            "end_timestamp": int(day_end.timestamp()),
            "average": 60,              # hourly averages
            "fields": "pm2.5_cf_1_a,pm2.5_cf_1_b,humidity",
        })
    response.raise_for_status()
    time.sleep(1)
    result = response.json()
    data = pd.DataFrame(result["data"], columns=result["fields"])
    if data.empty:
        return data

    # Averaging the two laser counters that the monitor reports
    a = data["pm2.5_cf_1_a"]
    b = data["pm2.5_cf_1_b"]
    raw_pm25 = (a + b) / 2

    # Checking if A and B disagree by a lot
    disagree = ((a - b).abs() > 5) & ((a - b).abs() / raw_pm25 > 0.70)
    raw_pm25[disagree] = None

    # EPA correction (Barkjohn et al., 2021) to match regulatory monitors.
    corrected = 0.524 * raw_pm25 - 0.0862 * data["humidity"] + 5.75

    return pd.DataFrame({
        "site_id": f"PA_{sensor.sensor_index}",
        "site_name": sensor.name,
        "latitude": sensor.latitude,
        "longitude": sensor.longitude,
        "time": pd.to_datetime(data["time_stamp"], unit="s", utc=True),
        "pm25": corrected.clip(lower=0),    # no negative concentrations
    })


#Converting hourly data to daily data and removing sites without enough information

def daily_average(hourly, day, source):
    """Average each site's hourly readings into one value for the day."""
    columns = ["date", "source", "site_id", "site_name", "latitude", "longitude", "pm25", "n_hours"]
    if hourly.empty:
        return pd.DataFrame(columns=columns)

    hourly = hourly.dropna(subset=["pm25"])
    daily = hourly.groupby(["site_id", "site_name", "latitude", "longitude"], as_index=False).agg(
        pm25=("pm25", "mean"),
        n_hours=("pm25", "count"),
    )
    daily = daily[daily["n_hours"] >= MIN_HOURS]     # drop sites with too little data (based off settings)
    daily["pm25"] = daily["pm25"].round(2)
    daily["date"] = day
    daily["source"] = source
    return daily[columns]


#Defaults to getting yesterday's data
first_day = date.fromisoformat(START_DAY) if START_DAY else date.today() - timedelta(days=1)
last_day = date.fromisoformat(END_DAY) if END_DAY else first_day

sensors = get_purpleair_sensors()
# Skip sensors that stopped reporting before our first day.
first_day_start = datetime(first_day.year, first_day.month, first_day.day, tzinfo=MINNEAPOLIS_TIME)
sensors = sensors[sensors["last_seen"] >= first_day_start.timestamp()]
print(f"Found {len(sensors)} outdoor PurpleAir sensors in the box")

airnow_days = []
purpleair_days = []

day = first_day
while day <= last_day:
    print(f"\n--- {day} ---")
    day_start = datetime(day.year, day.month, day.day, tzinfo=MINNEAPOLIS_TIME)
    day_end = day_start + timedelta(days=1)

    # AirNow
    hourly = get_airnow_hourly(day_start, day_end)
    airnow_days.append(daily_average(hourly, day, "AirNow"))
    print(f"AirNow: {len(airnow_days[-1])} monitors")

    # PurpleAir
    sensor_hours = []
    for sensor in sensors.itertuples():
        sensor_hours.append(get_purpleair_hourly(sensor, day_start, day_end))
    hourly = pd.concat(sensor_hours)
    purpleair_days.append(daily_average(hourly, day, "PurpleAir"))
    print(f"PurpleAir: {len(purpleair_days[-1])} sensors with a full day of data")

    day = day + timedelta(days=1)

# Save everything into one CSV
combined = pd.concat(purpleair_days + airnow_days)
DATA_FOLDER.mkdir(exist_ok=True)
output_file = DATA_FOLDER / f"combined_daily_{first_day}_{last_day}.csv"
combined.to_csv(output_file, index=False)
print(f"\nSaved {len(combined)} rows to {output_file}")
