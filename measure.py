import adafruit_dht
import board
import csv
from datetime import datetime
from dotenv import load_dotenv
import os 

load_dotenv()
DHT_SENSOR = adafruit_dht.DHT22(board.D4)
TEMP_CORR = float(os.getenv('TEMP_CORR')) 
HUM_CORR = float(os.getenv('HUM_CORR'))

# Define a function to get the daily log file name
def get_daily_log_filename():
    date_str = datetime.now().strftime("%Y-%m-%d")
    return f'./logs/temperature_{date_str}.csv'

def measure():
    # Read the sensor data
    try:
        temperature = DHT_SENSOR.temperature + TEMP_CORR
        humidity = DHT_SENSOR.humidity + HUM_CORR
        print(f'Temp: {temperature:.1f}*C, Hum: {humidity:.1f}%')
    except RuntimeError as err:
        print("Sensor read error:", err)
        temperature = None
        humidity = None

    # Open the daily CSV file and log the data
    if temperature is not None and humidity is not None:
        log_filename = get_daily_log_filename()
        try:
            with open(log_filename, 'a', newline='', encoding='utf-8') as file:
                writer = csv.writer(file)

                # Check if the file already has a header row
                if file.tell() == 0:
                    writer.writerow(["DateTime", "Temperature (°C)", "Humidity (%)"])

                writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), f"{temperature:.1f}", f"{humidity:.1f}"])
        except IOError as e:
            print("I/O error:", e)
    return temperature, humidity

if __name__ == '__main__':
   load_dotenv()
   temp, hum = measure()
   print(temp, hum)

