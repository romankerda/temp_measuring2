import os
import logging
from dotenv import load_dotenv
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

# --- Logging Configuration ---
# Create a logger object
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO) # Set the logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)

# Create handlers
# Console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO) # Set console logging level

# File handler
file_handler = logging.FileHandler('app.log')
file_handler.setLevel(logging.DEBUG) # Set file logging level

# Create formatters and add them to handlers
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(formatter)
file_handler.setFormatter(formatter)

# Add handlers to the logger
logger.addHandler(console_handler)
logger.addHandler(file_handler)

logger.info("Script started: Initializing logging and environment.")

# Load environment variables from .env file
load_dotenv()
logger.info("Environment variables loaded.")

# Import the measure function from measure.py
# Assuming 'measure.py' contains a function 'measure()' that returns temperature and humidity
# Example placeholder for 'measure' if it's not a separate file or not available in this context
try:
    from measure import measure
    logger.info("Successfully imported 'measure' function.")
except ImportError:
    logger.error("Could not import 'measure' function. Please ensure 'measure.py' exists and is accessible.")
    # Define a dummy measure function to allow the script to run for demonstration purposes
    def measure():
        logger.warning("Using dummy measure function: Returning default values (25.0, 60.0).")
        return 25.0, 60.0


# Retrieve InfluxDB configuration from environment variables
url = os.getenv("INFLUXDB_URL")
token = os.getenv("INFLUXDB_TOKEN")
org = os.getenv("INFLUXDB_ORG")
bucket = os.getenv("INFLUXDB_BUCKET")

# Validate environment variables
if not all([url, token, org, bucket]):
    logger.critical("Missing one or more InfluxDB environment variables. Please check .env file.")
    logger.critical(f"URL: {url}, Token: {'*' * len(token) if token else 'None'}, Org: {org}, Bucket: {bucket}")
    exit(1) # Exit if essential variables are missing

logger.debug(f"InfluxDB URL: {url}")
logger.debug(f"InfluxDB Org: {org}")
logger.debug(f"InfluxDB Bucket: {bucket}")


# InfluxDB client initialization
client = None
try:
    client = InfluxDBClient(url=url, token=token, org=org)
    write_api = client.write_api(write_options=SYNCHRONOUS)
    logger.info("Successfully connected to InfluxDB.")
except Exception as e:
    logger.error(f"Failed to connect to InfluxDB: {e}", exc_info=True)
    exit(1) # Exit if connection fails

# Measure temperature and humidity
temperature = None
humidity = None
try:
    temperature, humidity = measure()
    logger.info(f"Measurement successful: Temp={temperature:.1f}°C, Hum={humidity:.1f}%")
except Exception as e:
    logger.error(f"Failed to measure temperature and humidity: {e}", exc_info=True)
    # If measurement fails, we might want to log but continue or exit depending on criticality
    exit(1) # Exit if measurement fails, as there's no data to write


# Create InfluxDB Point
point = (
    Point("weather")
    .tag("location", "bedroom")
    .field("temperature", temperature)
    .field("humidity", humidity)
)
logger.debug(f"InfluxDB point created: {point.to_line_protocol()}")


# Write data to InfluxDB
try:
    write_api.write(bucket=bucket, org=org, record=point)
    logger.info("Data successfully written to InfluxDB.")
except Exception as e:
    logger.error(f"Failed to write data to InfluxDB: {e}", exc_info=True)
finally:
    # Always close the InfluxDB client connection
    if client:
        client.close()
        logger.info("InfluxDB client connection closed.")

logger.info("Script finished.")

