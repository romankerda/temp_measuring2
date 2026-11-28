import atexit
import csv
from datetime import datetime
import math
import os
from pathlib import Path
import time

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
load_dotenv(BASE_DIR / ".env")
DHT_SENSOR = None


def get_sensor():
    """Initialize once so retries can reuse the sensor without PulseIO."""
    global DHT_SENSOR
    if DHT_SENSOR is None:
        try:
            import adafruit_dht
            import board
        except ImportError as err:
            raise RuntimeError(
                "Cannot load DHT22/GPIO libraries. Install requirements.txt "
                f"in the environment used by start.sh. Details: {err}"
            ) from err

        pin_name = os.getenv("DHT_PIN", "4").strip().upper()
        if pin_name.isdecimal():
            pin_name = f"D{pin_name}"
        if not pin_name.startswith("D") or not pin_name[1:].isdecimal():
            raise RuntimeError("DHT_PIN must be a BCM GPIO number, for example 4 or D4.")
        pin = getattr(board, pin_name, None)
        if pin is None:
            raise RuntimeError(f"DHT_PIN={pin_name} is unavailable on this board.")

        # Adafruit's supported Linux fallback avoids the PulseIn helper process.
        DHT_SENSOR = adafruit_dht.DHT22(pin, use_pulseio=False)
    return DHT_SENSOR


def close_sensor():
    global DHT_SENSOR
    if DHT_SENSOR is not None:
        sensor, DHT_SENSOR = DHT_SENSOR, None
        try:
            sensor.exit()
        except Exception as err:
            print("Sensor cleanup error:", err)


atexit.register(close_sensor)


def get_daily_log_filename():
    date_str = datetime.now().strftime("%Y-%m-%d")
    return LOG_DIR / f"temperature_{date_str}.csv"


def measure():
    try:
        temp_corr = float(os.getenv("TEMP_CORR", "0"))
        hum_corr = float(os.getenv("HUM_CORR", "0"))
        sensor = get_sensor()
        temperature = sensor.temperature
        humidity = sensor.humidity
        if temperature is None or humidity is None:
            raise RuntimeError("DHT22 returned no temperature or humidity; retry after 2 seconds.")
        temperature += temp_corr
        humidity += hum_corr
        if not math.isfinite(temperature) or not math.isfinite(humidity):
            raise RuntimeError("Sensor readings and calibration offsets must be finite numbers.")
    except PermissionError as err:
        print(
            "GPIO access denied. Check /dev/gpiochip* permissions and membership "
            f"of the gpio group, then log in again. Details: {err}"
        )
        return None, None
    except (RuntimeError, OSError, ValueError) as err:
        print("Sensor setup/read error:", err)
        return None, None

    print(f"Temp: {temperature:.1f}*C, Hum: {humidity:.1f}%")
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with get_daily_log_filename().open("a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            if file.tell() == 0:
                writer.writerow(["DateTime", "Temperature (°C)", "Humidity (%)"])
            writer.writerow([
                datetime.now().strftime("%Y-%m-%d %H:%M"),
                f"{temperature:.1f}",
                f"{humidity:.1f}",
            ])
    except OSError as err:
        print("I/O error:", err)
    return temperature, humidity


if __name__ == "__main__":
    for attempt in range(5):
        temp, hum = measure()
        if temp is not None and hum is not None:
            break
        if attempt < 4:
            time.sleep(2)
    else:
        raise SystemExit("Failed to obtain DHT22 data after 5 attempts.")

