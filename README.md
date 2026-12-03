# DHT22 temperature and humidity logger

Reads a DHT22 on a Raspberry Pi, writes daily CSV logs, and uploads temperature
and humidity to InfluxDB for Grafana. Failed uploads are buffered in
`sensor_backlog.csv` and retried on the next successful measurement.

## Raspberry Pi 5 with Ubuntu Server

The default data pin is **BCM GPIO4, physical pin 7**. Keep your existing DHT22
wiring. Set `DHT_PIN` if your sensor uses a different BCM GPIO number.

The reader uses Adafruit's Linux `use_pulseio=False` mode and the current Blinka
GPIO backend. It does not assume a particular `/dev/gpiochipN` number.
See the [Adafruit DHT example](https://github.com/adafruit/Adafruit_CircuitPython_DHT/blob/main/examples/dht_simpletest.py)
and [Blinka installation instructions](https://pypi.org/project/Adafruit-Blinka/).

Install dependencies on the Pi, inside the project directory:

```sh
sudo apt update
sudo apt install python3-venv python3-dev build-essential
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

If you already use `venv`, install into `venv/bin/python` instead. `start.sh`
chooses `.venv` first, then `venv`, and runs from the project directory.
Alternatively, use `uv sync` with the included project and lock files.

## Configuration

Keep your existing InfluxDB settings and calibration offsets in `.env`:

```dotenv
INFLUXDB_URL=http://your-influxdb-server:8086
INFLUXDB_TOKEN=your-token
INFLUXDB_ORG=your-org
INFLUXDB_BUCKET=your-bucket
DHT_PIN=4
TEMP_CORR=0
HUM_CORR=0
```

`TEMP_CORR` and `HUM_CORR` default to zero when absent. Existing values are added
to the raw readings. Process environment variables take precedence over `.env`.

## Run

Test the sensor alone before testing uploads:

```sh
.venv/bin/python measure.py
```

Then run the logger and uploader:

```sh
./start.sh
```

Reads are retried up to five times with a two-second delay. Failed reads are not
logged or uploaded, and the command exits with a failure status if all attempts
fail. Successful readings are logged under `logs/temperature_YYYY-MM-DD.csv`.

Each invocation takes one reading and exits. Set the interval in your scheduler
(for example, once per minute) to control how often the work runs. CSV buffering
uses Python's standard library without loading pandas or NumPy. Cached readings
are uploaded in batches of at most 500 points, and the backlog file is retained
until every batch succeeds.

If GPIO access is denied, check `ls -l /dev/gpiochip*` and `id` on the Pi. The
user running the application needs read/write access to the header GPIO
controller, normally through the `gpio` group. If the device belongs to `gpio`
and permits group access, add your user with `sudo usermod -aG gpio "$USER"`
and log out and back in. A serial-port or `dialout` change does not grant GPIO
access.

## Checks without hardware

```sh
python3 -m unittest -v test_measure test_grafana3
sh -n start.sh
```

These tests mock the DHT22 and InfluxDB; actual GPIO timing and permissions must
be checked on the Pi.
