import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import check_container
finally:
    sys.path.pop(0)


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.run = Mock(return_value=json.dumps([{"State": {"Running": True}}]))
        self.response = MagicMock()
        self.response.__enter__.return_value.status = 200

    def test_connection_reset_then_success(self):
        with patch.object(check_container, "urlopen", side_effect=[
            ConnectionResetError(104, "Connection reset by peer"), self.response
        ]) as request, patch.object(check_container.time, "sleep") as sleep:
            check_container.wait_until_ready("http://localhost", "container", self.run)
        self.assertEqual(request.call_count, 2)
        self.run.assert_called_once_with("inspect", "container")
        sleep.assert_called_once_with(0.25)

    def test_repeated_resets_stop_at_deadline(self):
        with patch.object(check_container, "urlopen", side_effect=ConnectionResetError), \
                patch.object(check_container.time, "monotonic", side_effect=[0, 29, 30]), \
                patch.object(check_container.time, "sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "within 30 seconds"):
                check_container.wait_until_ready("http://localhost", "container", self.run)
        sleep.assert_called_once_with(0.25)

    def test_exited_container_fails_without_retry(self):
        self.run.return_value = json.dumps([{"State": {
            "Running": False, "OOMKilled": True, "ExitCode": 137
        }}])
        with patch.object(check_container, "urlopen", side_effect=ConnectionResetError), \
                patch.object(check_container.time, "sleep") as sleep:
            with self.assertRaisesRegex(AssertionError, "Nginx exited.*OOMKilled"):
                check_container.wait_until_ready("http://localhost", "container", self.run)
        sleep.assert_not_called()

    def test_unexpected_status_is_not_retried(self):
        self.response.__enter__.return_value.status = 503
        with patch.object(check_container, "urlopen", return_value=self.response), \
                patch.object(check_container.time, "sleep") as sleep:
            with self.assertRaises(AssertionError):
                check_container.wait_until_ready("http://localhost", "container", self.run)
        sleep.assert_not_called()
