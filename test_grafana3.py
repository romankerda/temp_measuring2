from contextlib import ExitStack
import csv
import io
import os
import runpy
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch


SCRIPT = Path(__file__).with_name("grafana3.py")


class UploadTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        original_directory = Path.cwd()
        self.addCleanup(os.chdir, original_directory)
        os.chdir(temporary.name)
        self.buffer = Path("sensor_backlog.csv")

    def run_script(self, reading, write_errors=None):
        reader = types.ModuleType("measure")
        reader.measure = MagicMock(return_value=reading)
        influx = types.ModuleType("influxdb_client")
        influx.InfluxDBClient = MagicMock()

        def make_point(*args):
            point = MagicMock()
            point.tag.return_value = point
            point.field.return_value = point
            point.time.return_value = point
            return point

        influx.Point = MagicMock(side_effect=make_point)
        influx.InfluxDBClient.return_value.write_api.return_value.write.side_effect = write_errors
        write_api = types.ModuleType("influxdb_client.client.write_api")
        write_api.SYNCHRONOUS = object()
        logger = MagicMock()

        with ExitStack() as stack:
            stack.enter_context(patch.dict("sys.modules", {
                "measure": reader,
                "pandas": None,
                "influxdb_client": influx,
                "influxdb_client.client.write_api": write_api,
            }))
            stack.enter_context(patch("logging.getLogger", return_value=logger))
            stack.enter_context(patch("logging.FileHandler"))
            stack.enter_context(patch("dotenv.load_dotenv"))
            stack.enter_context(patch("time.sleep"))
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
                status = 0
            except SystemExit as err:
                status = err.code
        return status, influx, reader

    def seed_backlog(self, count):
        rows = ["time,temp,hum\n"]
        rows.extend(
            f"2026-12-01T00:00:00.{index:06d}+00:00,23.5,55.0\n"
            for index in range(count)
        )
        contents = "".join(rows)
        self.buffer.write_text(contents, encoding="utf-8")
        return contents

    def test_failed_readings_never_reach_influxdb_or_backlog(self):
        status, influx, reader = self.run_script((None, None))
        self.assertEqual(status, 1)
        self.assertEqual(reader.measure.call_count, 5)
        influx.InfluxDBClient.assert_not_called()
        influx.Point.assert_not_called()
        self.assertFalse(self.buffer.exists())

    def test_valid_reading_is_uploaded(self):
        status, influx, reader = self.run_script((23.5, 55.0))
        self.assertEqual(status, 0)
        reader.measure.assert_called_once()
        client = influx.InfluxDBClient.return_value
        client.write_api.return_value.write.assert_called_once()
        client.close.assert_called_once()
        self.assertFalse(self.buffer.exists())

    def test_failed_upload_is_cached_as_csv(self):
        status, influx, _ = self.run_script(
            (23.5, 55.0), write_errors=OSError("offline")
        )
        self.assertEqual(status, 0)
        rows = list(csv.DictReader(io.StringIO(self.buffer.read_text(encoding="utf-8"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(float(rows[0]["temp"]), 23.5)
        self.assertEqual(float(rows[0]["hum"]), 55.0)
        # The cached reading keeps the timestamp captured for the current point.
        write = influx.InfluxDBClient.return_value.write_api.return_value.write
        point = write.call_args.kwargs["record"]
        self.assertEqual(rows[0]["time"], point.time.call_args.args[0])

    def test_existing_backlog_uploads_in_bounded_batches(self):
        self.seed_backlog(1001)
        status, influx, _ = self.run_script((23.5, 55.0))
        self.assertEqual(status, 0)
        calls = influx.InfluxDBClient.return_value.write_api.return_value.write.call_args_list
        self.assertEqual(len(calls), 4)
        self.assertEqual([len(call.kwargs["record"]) for call in calls[:-1]], [500, 500, 1])
        first_point = calls[0].kwargs["record"][0]
        first_point.field.assert_any_call("temperature", 23.5)
        first_point.field.assert_any_call("humidity", 55.0)
        first_point.time.assert_called_once_with("2026-12-01T00:00:00.000000+00:00")
        self.assertFalse(self.buffer.exists())

    def test_partial_backlog_failure_preserves_entire_file(self):
        original = self.seed_backlog(501)
        status, influx, _ = self.run_script(
            (23.5, 55.0), write_errors=[None, OSError("offline"), None]
        )
        self.assertEqual(status, 0)
        self.assertEqual(self.buffer.read_text(encoding="utf-8"), original)
        self.assertEqual(influx.InfluxDBClient.return_value.write_api.return_value.write.call_count, 3)

    def test_failed_backlog_and_current_upload_append_one_row(self):
        self.seed_backlog(1)
        status, _, _ = self.run_script((23.5, 55.0), write_errors=OSError("offline"))
        self.assertEqual(status, 0)
        rows = list(csv.reader(io.StringIO(self.buffer.read_text(encoding="utf-8"))))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], ["time", "temp", "hum"])
        self.assertEqual(rows[1][0], "2026-12-01T00:00:00.000000+00:00")
        self.assertEqual(rows[2][1:], ["23.5", "55.0"])

    def test_empty_backlog_does_not_send_an_empty_batch(self):
        self.seed_backlog(0)
        status, influx, _ = self.run_script((23.5, 55.0))
        self.assertEqual(status, 0)
        influx.InfluxDBClient.return_value.write_api.return_value.write.assert_called_once()
        self.assertFalse(self.buffer.exists())

    def test_empty_buffer_receives_a_header_on_failed_upload(self):
        self.buffer.touch()
        status, _, _ = self.run_script((23.5, 55.0), write_errors=OSError("offline"))
        self.assertEqual(status, 0)
        rows = list(csv.reader(io.StringIO(self.buffer.read_text(encoding="utf-8"))))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], ["time", "temp", "hum"])


if __name__ == "__main__":
    unittest.main()
