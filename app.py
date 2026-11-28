import Adafruit_DHT
import csv
from datetime import datetime

DHT_SENSOR = Adafruit_DHT.DHT22
DHT_PIN = 4
TEMP_CORR = -5.8
HUM_CORR = +20
# Define a function to get the daily log file name
def get_daily_log_filename():
    date_str = datetime.now().strftime("%Y-%m-%d")
    return f'./logs/temperature_{date_str}.csv'

# Read the sensor data
try:
    humidity_dht22, temperature_dht22 = Adafruit_DHT.read_retry(DHT_SENSOR, DHT_PIN)
    temperature = temperature_dht22 + TEMP_CORR
    humidity = humidity_dht22 + HUM_CORR
    print(f'Temp: {temperature:.1f}*C, Hum: {humidity:.1f}%')
except RuntimeError as err:
    print(err.args[0])

# Open the daily CSV file and log the data
log_filename = get_daily_log_filename()
file_exists = False

try:
    with open(log_filename, 'a', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)

        # Check if the file already has a header row
        file_exists = file.tell() > 0
        if not file_exists:
            # Write header row
            writer.writerow(["DateTime", "Temperature (°C)", "Humidity (%)"])

        # Write data row
        writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), f"{temperature:.1f}", f"{humidity:.1f}"])
except IOError as e:
    print("I/O error:", e)
