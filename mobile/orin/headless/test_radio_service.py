from contextlib import ExitStack, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import radio_service as radio


class RadioServiceTest(unittest.TestCase):
    def setUp(self):
        self.patches = ExitStack()
        self.addCleanup(self.patches.close)
        scratch = self.patches.enter_context(tempfile.TemporaryDirectory())
        root = Path(scratch)
        lock = root / "radio.lock"
        lock.touch()
        self.lease = root / "panda.json"
        self.patches.enter_context(patch.object(radio, "LOCK", lock))
        self.patches.enter_context(patch.object(radio, "LEASE", self.lease))
        self.patches.enter_context(redirect_stdout(StringIO()))

    def test_waits_for_wired_route_and_active_bench(self):
        with patch.object(radio, "wired_ready", return_value=False), patch.object(radio, "command") as command:
            self.assertFalse(radio.ready())
            command.assert_not_called()
        with radio.radio_lock(), patch.object(radio, "available") as available:
            self.assertFalse(radio.ready())
            available.assert_not_called()

    def test_claim_then_release_restores_hotspot_and_clears_lease(self):
        profile = "00000000-0000-0000-0000-000000000001"
        with (
            patch.object(radio, "panda_present", return_value=True),
            patch.object(radio, "wired_ready", return_value=True),
            patch.object(radio, "radio_mode", side_effect=["AP", "monitor"]),
            patch.object(radio, "active_connection", return_value=radio.HOTSPOT),
            patch.object(radio, "active_profile", return_value=profile),
            patch.object(radio, "unit_state", return_value="inactive"),
            patch.object(radio, "command") as command,
        ):
            radio.claim()
            self.assertEqual(json.loads(self.lease.read_text())["profile"], profile)
            self.assertFalse(radio.ready())
            radio.release()
        self.assertFalse(self.lease.exists())
        calls = [call.args for call in command.call_args_list]
        self.assertIn((radio.IW, "dev", radio.RADIO, "set", "type", "monitor"), calls)
        self.assertIn((radio.IW, "dev", radio.RADIO, "set", "type", "managed"), calls)
        self.assertIn((radio.NMCLI, "--wait", "15", "connection", "up", "uuid", profile, "ifname", radio.RADIO), calls)
        self.assertEqual(calls[-1], (radio.SYSTEMCTL, "--no-block", "start", radio.HOTSPOT_SERVICE))

    def test_failed_claim_still_recovers_radio(self):
        error = subprocess.CalledProcessError(1, [radio.IW])
        with (
            patch.object(radio, "panda_present", return_value=True),
            patch.object(radio, "wired_ready", return_value=True),
            patch.object(radio, "available", return_value=True),
            patch.object(radio, "active_connection", return_value="--"),
            patch.object(radio, "unit_state", return_value="inactive"),
            patch.object(radio, "command", side_effect=error),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                radio.claim()
            self.assertTrue(json.loads(self.lease.read_text())["changed"])
        with patch.object(radio, "panda_present", return_value=True), patch.object(radio, "restore_radio") as restore:
            radio.release()
            restore.assert_called_once_with(None)
        self.assertFalse(self.lease.exists())

    def test_wired_link_loss_stops_the_receiver(self):
        receiver = Mock()
        receiver.poll.return_value = None
        event = Mock()
        event.wait.return_value = False
        with (
            patch.object(radio, "wired_ready", side_effect=[True, False]),
            patch.object(radio.signal, "signal"),
            patch.object(radio.threading, "Event", return_value=event),
            patch.object(radio.subprocess, "Popen", return_value=receiver) as launch,
        ):
            self.assertEqual(radio.run("/credentials/awareness.json"), 0)
        self.assertIn("--awareness-config", launch.call_args.args[0])
        self.assertNotIn("--sudo", launch.call_args.args[0])
        receiver.terminate.assert_called_once_with()

    def test_run_uses_systemd_managed_credentials(self):
        with patch.dict(radio.os.environ, {"CREDENTIALS_DIRECTORY": "/credentials"}), patch.object(radio, "run") as run:
            radio.main(["run"])
        run.assert_called_once_with("/credentials/awareness.json")


if __name__ == "__main__":
    unittest.main()
