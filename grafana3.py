import os
import logging
import time
import pandas as pd
from datetime import datetime, timezone
from dotenv import load_dotenv
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

# --- Logging Configuration ---
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
console_handler = logging.StreamHandler()
file_handler = logging.FileHandler('app.log')
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(formatter)
file_handler.setFormatter(formatter)
logger.addHandler(console_handler)
logger.addHandler(file_handler)

load_dotenv()

# --- Config & Buffer Path ---
BUFFER_FILE = "sensor_backlog.csv"
url = os.getenv("INFLUXDB_URL")
token = os.getenv("INFLUXDB_TOKEN")
org = os.getenv("INFLUXDB_ORG")
bucket = os.getenv("INFLUXDB_BUCKET")

try:
    from measure import measure
    logger.info("Successfully imported 'measure' function.")
except ImportError as err:
    logger.critical("Could not import the sensor reader: %s", err)
    raise SystemExit(1)

def save_to_local_buffer(temp, hum, ts):
    """Saves data to a local CSV file."""
    data = {"time": [ts], "temp": [float(temp)], "hum": [float(hum)]}
    df = pd.DataFrame(data)
    df.to_csv(BUFFER_FILE, mode='a', index=False, header=not os.path.exists(BUFFER_FILE))
    logger.warning(f"Data cached locally: {temp}°C at {ts}")

def process_backlog(write_api):
    """Uploads cached data."""
    if not os.path.exists(BUFFER_FILE):
        return
    logger.info("Backlog found. Attempting upload...")
    try:
        df = pd.read_csv(BUFFER_FILE)
        points = []
        for _, row in df.iterrows():
            points.append(
                Point("weather")
                .tag("location", "bedroom")
                .field("temperature", float(row['temp']))
                .field("humidity", float(row['hum']))
                .time(row['time'])
            )
        write_api.write(bucket=bucket, org=org, record=points)
        os.remove(BUFFER_FILE)
        logger.info(f"Successfully uploaded {len(points)} cached points.")
    except Exception as e:
        logger.error(f"Could not upload backlog: {e}")

# --- Step 1: Measurement Logic ---
MAX_RETRIES = 5
RETRY_DELAY_SECONDS = 2
temperature, humidity = None, None
measurement_successful = False
retries = 0

while retries < MAX_RETRIES:
    try:
        temperature, humidity = measure()
        if temperature is not None and humidity is not None:
            # Capture timestamp the moment measurement succeeds
            capture_time = datetime.now(timezone.utc).isoformat()
            logger.info(f"Measurement success: {temperature}°C")
            measurement_successful = True
            break
        else:
            retries += 1
            time.sleep(RETRY_DELAY_SECONDS)
    except Exception as e:
        logger.error(f"Measure error: {e}")
        retries += 1
        time.sleep(RETRY_DELAY_SECONDS)

# --- Step 2: Write Logic ---
if measurement_successful:
    client = None
    try:
        client = InfluxDBClient(url=url, token=token, org=org, timeout=5000)
        write_api = client.write_api(write_options=SYNCHRONOUS)
        
        # Try backlog first
        process_backlog(write_api)
        
        # Send current
        current_point = (
            Point("weather")
            .tag("location", "bedroom")
            .field("temperature", float(temperature))
            .field("humidity", float(humidity))
            .time(capture_time)
        )
        write_api.write(bucket=bucket, org=org, record=current_point)
        logger.info("Current data sent to InfluxDB.")

    except Exception as e:
        logger.error(f"Server unreachable. Saving to buffer.")
        save_to_local_buffer(temperature, humidity, capture_time)
    finally:
        if client:
            client.close()
else:
    logger.critical("Failed to obtain sensor data after all retries.")
    raise SystemExit(1)

logger.info("Script finished.")
