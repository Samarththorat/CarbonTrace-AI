import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

import carbontrace_agent.main as agent_main
from carbontrace_agent.api_client import AgentApiClient
from carbontrace_agent.collector import TelemetryCollector
from carbontrace_agent.config import AgentConfig, validate_api_base_url
from carbontrace_agent.queue import TelemetryQueue
from carbontrace_agent.retry import with_retries


class ConfigTests(unittest.TestCase):
    def test_https_required_except_localhost(self):
        self.assertEqual(validate_api_base_url("https://example.test/"), "https://example.test")
        self.assertEqual(validate_api_base_url("http://localhost:8000"), "http://localhost:8000")
        with self.assertRaises(ValueError):
            validate_api_base_url("http://example.test")

    def test_config_reads_interval_and_retry_bounds(self):
        with patch.dict(
            os.environ,
            {
                "API_BASE_URL": "https://api.example.test",
                "INTERVAL_SECONDS": "15",
                "RETRY_BASE_SECONDS": "2",
                "RETRY_MAX_SECONDS": "8",
            },
            clear=True,
        ):
            config = AgentConfig.from_env()
        self.assertEqual(config.interval_seconds, 15)
        self.assertEqual(config.retry_max_seconds, 8)


class CollectorTests(unittest.TestCase):
    def test_payload_limits_processes_and_contains_only_approved_data(self):
        fake_psutil = Mock()
        fake_psutil.Error = type("PsutilError", (Exception,), {})
        fake_psutil.cpu_percent.return_value = 22.5
        fake_psutil.virtual_memory.return_value.percent = 44.0
        fake_psutil.boot_time.return_value = 100
        process1 = Mock()
        process1.info = {"name": r"C:\Apps\editor.exe", "memory_percent": 4.5}
        process1.cpu_percent.return_value = 8
        process2 = Mock()
        process2.info = {"name": "browser.exe", "memory_percent": 3.0}
        process2.cpu_percent.return_value = 125
        process3 = Mock()
        process3.info = {"name": "worker.exe", "memory_percent": 1.0}
        process3.cpu_percent.return_value = 1
        fake_psutil.process_iter.return_value = [process1, process2, process3]
        windows_metrics = Mock()
        windows_metrics.sample.return_value = (30.0, 80.0, "battery")

        with patch("carbontrace_agent.collector.time.time", return_value=200):
            payload = TelemetryCollector(
                max_processes=2,
                psutil_module=fake_psutil,
                platform_name="Windows",
                windows_metrics=windows_metrics,
            ).collect("device-1")

        self.assertEqual(payload["device_id"], "device-1")
        self.assertEqual(payload["uptime_seconds"], 100)
        self.assertEqual(payload["idle_seconds"], 30.0)
        self.assertEqual(payload["battery_percent"], 80.0)
        self.assertEqual(payload["power_source"], "battery")
        self.assertEqual(payload["measurement_type"], "unavailable")
        self.assertIsNone(payload["gpu_utilization_percent"])
        self.assertIsNone(payload["cpu_energy_joules"])
        self.assertEqual([p["name"] for p in payload["processes"]], ["browser.exe", "editor.exe"])
        self.assertTrue(all(set(p) == {"name", "cpu_percent", "memory_percent"} for p in payload["processes"]))
        self.assertEqual(payload["processes"][0]["cpu_percent"], 100)
        self.assertFalse({"command_line", "environment", "path", "documents"} & set(payload))
        fake_psutil.process_iter.assert_called_once_with(attrs=["name", "memory_percent"])
        process3.cpu_percent.assert_not_called()

    def test_unsupported_platform_reports_unavailable_measurements(self):
        fake_psutil = Mock()
        fake_psutil.cpu_percent.return_value = 0
        fake_psutil.virtual_memory.return_value.percent = 0
        fake_psutil.boot_time.return_value = 0
        fake_psutil.process_iter.return_value = []
        windows_metrics = Mock()
        with patch("carbontrace_agent.collector.time.time", return_value=5):
            payload = TelemetryCollector(
                psutil_module=fake_psutil,
                platform_name="Linux",
                windows_metrics=windows_metrics,
            ).collect("device-2")
        self.assertIsNone(payload["idle_seconds"])
        self.assertIsNone(payload["battery_percent"])
        self.assertEqual(payload["power_source"], "unknown")
        windows_metrics.sample.assert_not_called()

    def test_device_identifier_is_uuid_and_registration_uses_host_identity(self):
        from uuid import UUID

        from carbontrace_agent.identity import new_device_id, registration_payload

        device_id = new_device_id()
        self.assertEqual(str(UUID(device_id)), device_id)
        with patch("carbontrace_agent.identity.platform.node", return_value="WORKSTATION-1"), patch(
            "carbontrace_agent.identity.platform.system", return_value="Windows"
        ):
            payload = registration_payload(device_id, "1.0.0")
        self.assertEqual(payload, {
            "device_id": device_id,
            "hostname": "WORKSTATION-1",
            "operating_system": "Windows",
            "agent_version": "1.0.0",
        })


class ApiClientTests(unittest.TestCase):
    @patch("carbontrace_agent.api_client.urlopen")
    def test_registration_contract_and_token_header(self, urlopen):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"device_id":"d1","agent_token":"secret"}'
        urlopen.return_value = response
        result = AgentApiClient("https://api.example.test").register(
            {"device_id": "d1"}, "enrollment-jwt"
        )
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.example.test/api/agent/register")
        self.assertEqual(request.get_header("Authorization"), "Bearer enrollment-jwt")
        self.assertEqual(json.loads(request.data), {"device_id": "d1"})
        self.assertEqual(result["agent_token"], "secret")

    @patch("carbontrace_agent.api_client.urlopen")
    def test_telemetry_uses_agent_token_header(self, urlopen):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"ok":true}'
        urlopen.return_value = response
        AgentApiClient("https://api.example.test").send_telemetry(
            {"device_id": "d1"}, "agent-secret"
        )
        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url, "https://api.example.test/api/agent/telemetry"
        )
        self.assertEqual(request.get_header("X-agent-token"), "agent-secret")

    @patch("carbontrace_agent.api_client.urlopen")
    def test_empty_success_response_is_accepted(self, urlopen):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b""
        urlopen.return_value = response
        self.assertEqual(
            AgentApiClient("https://api.example.test").send_telemetry(
                {"device_id": "d1"}, "agent-secret"
            ),
            {},
        )


class RetryTests(unittest.TestCase):
    def test_retries_transient_failures_with_capped_backoff(self):
        operation = Mock(side_effect=[URLError("offline"), URLError("offline"), "ok"])
        sleep = Mock()
        result = with_retries(operation, 5, 1, 1.5, sleep=sleep)
        self.assertEqual(result, "ok")
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 1.5])

    def test_does_not_retry_client_errors(self):
        error = HTTPError("https://api.example.test", 401, "unauthorized", {}, BytesIO())
        operation = Mock(side_effect=error)
        sleep = Mock()
        with self.assertRaises(HTTPError):
            with_retries(operation, 4, 1, 4, sleep=sleep)
        sleep.assert_not_called()


class EnrollmentOutputTests(unittest.TestCase):
    class InteractiveOutput(StringIO):
        def isatty(self):
            return True

    def setUp(self):
        self.config = AgentConfig(
            api_base_url="https://api.example.test",
            enrollment_jwt="enrollment-jwt",
            device_id="device-1",
        )
        self.result = {"device_id": "device-1", "agent_token": "sensitive-agent-token"}

    def test_enrollment_hides_agent_token_by_default(self):
        with_retries = Mock(return_value=self.result)
        api_client = Mock()
        output = StringIO()
        with patch.object(agent_main, "with_retries", with_retries), patch.object(
            agent_main, "AgentApiClient", api_client
        ), redirect_stdout(output):
            self.assertEqual(agent_main.run(self.config), 0)
        self.assertIn("DEVICE_ID=device-1", output.getvalue())
        self.assertNotIn("sensitive-agent-token", output.getvalue())

    def test_enrollment_token_requires_explicit_opt_in(self):
        with_retries = Mock(return_value=self.result)
        api_client = Mock()
        output = self.InteractiveOutput()
        with patch.object(agent_main, "with_retries", with_retries), patch.object(
            agent_main, "AgentApiClient", api_client
        ), redirect_stdout(output):
            self.assertEqual(agent_main.run(self.config, show_agent_token=True), 0)
        self.assertIn("AGENT_TOKEN=sensitive-agent-token", output.getvalue())

    def test_cli_refuses_to_show_token_when_stdout_is_redirected(self):
        output = StringIO()
        errors = StringIO()
        from_env = Mock()
        api_client = Mock()
        with patch.object(agent_main, "AgentConfig") as agent_config, patch.object(
            agent_main, "load_dotenv"
        ), patch.object(agent_main, "configure_logging"), patch.object(
            agent_main, "AgentApiClient", api_client
        ), redirect_stdout(output), redirect_stderr(errors):
            agent_config.from_env = from_env
            from_env.return_value = self.config
            self.assertEqual(agent_main.main(["--show-agent-token"]), 2)
        from_env.assert_called_once_with()
        api_client.assert_not_called()
        self.assertIn("not an interactive terminal", errors.getvalue())


class QueueTests(unittest.TestCase):
    def test_queue_persists_deduplicates_and_acknowledges(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "queue.sqlite3")
            queue = TelemetryQueue(path, max_records=10)
            payload = {"device_id": "device-1", "timestamp": "2026-01-01T00:00:00Z"}
            self.assertTrue(queue.enqueue(payload))
            self.assertFalse(queue.enqueue(payload))
            self.assertEqual(queue.size(), 1)
            pending = queue.pending()
            self.assertEqual(pending[0]["payload"], payload)
            queue.mark_attempt(pending[0]["record_id"])
            queue.acknowledge(pending[0]["record_id"])
            self.assertEqual(queue.size(), 0)

            reloaded = TelemetryQueue(path, max_records=10)
            self.assertTrue(reloaded.enqueue(payload))
            self.assertEqual(reloaded.size(), 1)

    def test_queue_bounded_by_max_records(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = TelemetryQueue(os.path.join(directory, "queue.sqlite3"), max_records=2)
            for index in range(4):
                queue.enqueue({
                    "device_id": "device-1",
                    "timestamp": f"2026-01-01T00:00:{index:02d}Z",
                })
            self.assertEqual(queue.size(), 2)


if __name__ == "__main__":
    unittest.main()
