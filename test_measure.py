import csv
import io
import os
import sys
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import MagicMock, PropertyMock, patch

import measure


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.log_dir = Path(temporary.name) / "logs"
        self.sensor = MagicMock(temperature=23.5, humidity=55.0)
        self.driver = types.ModuleType("adafruit_dht")
        self.driver.DHT22 = MagicMock(return_value=self.sensor)
        self.board = types.ModuleType("board")
        self.board.D4 = object()
        self.board.D17 = object()
        patches = [
            patch.dict(os.environ, {}, clear=True),
            patch.dict("sys.modules", {"adafruit_dht": self.driver, "board": self.board}),
            patch.object(measure, "DHT_SENSOR", None),
            patch.object(measure, "LOG_DIR", self.log_dir),
            patch("sys.stdout", new_callable=io.StringIO),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def test_linux_mode_and_default_gpio4(self):
        self.assertEqual(measure.measure(), (23.5, 55.0))
        self.driver.DHT22.assert_called_once_with(self.board.D4, use_pulseio=False)

    def test_configured_bcm_pin(self):
        with patch.dict(os.environ, {"DHT_PIN": "17"}):
            measure.get_sensor()
        self.driver.DHT22.assert_called_once_with(self.board.D17, use_pulseio=False)

    def test_invalid_pin_does_not_construct_sensor(self):
        with patch.dict(os.environ, {"DHT_PIN": "TXD"}):
            self.assertEqual(measure.measure(), (None, None))
        self.driver.DHT22.assert_not_called()

    def test_existing_calibration_offsets_are_applied(self):
        with patch.dict(os.environ, {"TEMP_CORR": "-0.3", "HUM_CORR": "10"}):
            temperature, humidity = measure.measure()
        self.assertAlmostEqual(temperature, 23.2)
        self.assertEqual(humidity, 65.0)

    def test_log_directory_is_created_and_header_is_written_once(self):
        measure.measure()
        measure.measure()
        with measure.get_daily_log_filename().open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], ["DateTime", "Temperature (°C)", "Humidity (%)"])
        self.assertEqual(rows[1][1:], ["23.5", "55.0"])

    def test_missing_reading_is_not_logged(self):
        self.sensor.temperature = None
        self.assertEqual(measure.measure(), (None, None))
        self.assertFalse(self.log_dir.exists())

    def test_checksum_failure_can_be_retried_with_same_sensor(self):
        type(self.sensor).temperature = PropertyMock(
            side_effect=[RuntimeError("Checksum did not validate"), 23.5]
        )
        self.assertEqual(measure.measure(), (None, None))
        self.assertFalse(self.log_dir.exists())
        self.assertEqual(measure.measure(), (23.5, 55.0))
        self.driver.DHT22.assert_called_once()

    def test_gpio_permission_error_explains_access_requirement(self):
        self.driver.DHT22.side_effect = PermissionError("/dev/gpiochip0")
        self.assertEqual(measure.measure(), (None, None))
        self.assertIn("gpio group", sys.stdout.getvalue())
        self.assertFalse(self.log_dir.exists())

    def test_nonfinite_calibration_is_not_logged(self):
        with patch.dict(os.environ, {"TEMP_CORR": "nan"}):
            self.assertEqual(measure.measure(), (None, None))
        self.assertFalse(self.log_dir.exists())

    def test_missing_library_is_an_error_instead_of_dummy_data(self):
        with patch.dict("sys.modules", {"adafruit_dht": None}):
            self.assertEqual(measure.measure(), (None, None))
        self.assertFalse(self.log_dir.exists())

    def test_sensor_is_released_once(self):
        measure.get_sensor()
        measure.close_sensor()
        measure.close_sensor()
        self.sensor.exit.assert_called_once()
        self.assertIsNone(measure.DHT_SENSOR)


if __name__ == "__main__":
    unittest.main()
