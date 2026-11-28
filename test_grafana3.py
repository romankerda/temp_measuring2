from contextlib import ExitStack
import runpy
from pathlib import Path
import types
import unittest
from unittest.mock import MagicMock, patch


SCRIPT = Path(__file__).with_name("grafana3.py")


class UploadTests(unittest.TestCase):
    def run_script(self, reading):
        reader = types.ModuleType("measure")
        reader.measure = MagicMock(return_value=reading)
        pandas = types.ModuleType("pandas")
        pandas.DataFrame = MagicMock()
        influx = types.ModuleType("influxdb_client")
        influx.InfluxDBClient = MagicMock()
        influx.Point = MagicMock()
        write_api = types.ModuleType("influxdb_client.client.write_api")
        write_api.SYNCHRONOUS = object()
        logger = MagicMock()

        with ExitStack() as stack:
            stack.enter_context(patch.dict("sys.modules", {
                "measure": reader,
                "pandas": pandas,
                "influxdb_client": influx,
                "influxdb_client.client.write_api": write_api,
            }))
            stack.enter_context(patch("logging.getLogger", return_value=logger))
            stack.enter_context(patch("logging.FileHandler"))
            stack.enter_context(patch("dotenv.load_dotenv"))
            stack.enter_context(patch("time.sleep"))
            stack.enter_context(patch("os.path.exists", return_value=False))
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
                status = 0
            except SystemExit as err:
                status = err.code
        return status, influx, pandas, reader

    def test_failed_readings_never_reach_influxdb_or_backlog(self):
        status, influx, pandas, reader = self.run_script((None, None))
        self.assertEqual(status, 1)
        self.assertEqual(reader.measure.call_count, 5)
        influx.InfluxDBClient.assert_not_called()
        influx.Point.assert_not_called()
        pandas.DataFrame.assert_not_called()

    def test_valid_reading_is_uploaded(self):
        status, influx, pandas, reader = self.run_script((23.5, 55.0))
        self.assertEqual(status, 0)
        reader.measure.assert_called_once()
        client = influx.InfluxDBClient.return_value
        client.write_api.return_value.write.assert_called_once()
        client.close.assert_called_once()
        pandas.DataFrame.assert_not_called()


if __name__ == "__main__":
    unittest.main()
