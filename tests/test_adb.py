import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401
import handheld
from handheld_lib.adb import Adb, HandheldError, find_adb, parse_devices

HEADER = "List of devices attached\r\n"


def result(out=b"", err=b"", code=0):
    return subprocess.CompletedProcess([], code, out, err)


class FindAdb(unittest.TestCase):
    def test_env_override_wins(self):
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / "adb"
            real.write_text("")
            self.assertEqual(find_adb({"HANDHELD_ADB": str(real), "PATH": ""}), str(real))

    def test_wrong_override_is_reported(self):
        with self.assertRaisesRegex(HandheldError, "HANDHELD_ADB"):
            find_adb({"HANDHELD_ADB": "/nowhere/adb", "PATH": ""})

    def test_missing_adb_explains_how_to_get_it(self):
        with tempfile.TemporaryDirectory() as d, mock.patch("handheld_lib.adb.sdk_candidates", return_value=[Path(d) / "adb"]):
            with self.assertRaisesRegex(HandheldError, "platform-tools"):
                find_adb({"PATH": ""})

    def test_finds_sdk_folder(self):
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / "adb"
            real.write_text("")
            with mock.patch("handheld_lib.adb.sdk_candidates", return_value=[real]):
                self.assertEqual(find_adb({"PATH": ""}), str(real))


class Devices(unittest.TestCase):
    def adb(self, listing, serial=None):
        return Adb("adb", serial=serial, run=lambda *a, **k: result((HEADER + listing).encode()))

    def test_parses_states(self):
        out = HEADER + "A1\tdevice product:x model:AYN_Thor\r\nB2\tunauthorized usb:1\r\n"
        self.assertEqual(
            [(d.serial, d.state, d.model) for d in parse_devices(out)],
            [("A1", "device", "AYN_Thor"), ("B2", "unauthorized", "")],
        )

    def test_daemon_chatter_is_ignored(self):
        out = "* daemon not running; starting now at tcp:5037\n* daemon started successfully\n" + HEADER + "A1\tdevice\n"
        self.assertEqual([d.serial for d in parse_devices(out)], ["A1"])

    def test_select_unauthorized(self):
        with self.assertRaisesRegex(HandheldError, "(?i)accept.*on the console"):
            self.adb("A1\tunauthorized\n").select()

    def test_select_offline(self):
        with self.assertRaisesRegex(HandheldError, "(?i)unplug"):
            self.adb("A1\toffline\n").select()

    def test_select_none(self):
        with self.assertRaisesRegex(HandheldError, "(?s)USB debugging.*data cable"):
            self.adb("").select()

    def test_select_two_devices(self):
        with self.assertRaises(HandheldError) as e:
            self.adb("A1\tdevice model:AYN_Thor\nB2\tdevice model:Pixel\n").select()
        for text in ("AYN_Thor", "Pixel", "--serial"):
            self.assertIn(text, str(e.exception))

    def test_select_by_serial(self):
        listing = "A1\tdevice model:AYN_Thor\nB2\tdevice model:Pixel\n"
        self.assertEqual(self.adb(listing, serial="B2").select().model, "Pixel")

    def test_unknown_serial(self):
        with self.assertRaisesRegex(HandheldError, "C3"):
            self.adb("A1\tdevice\n", serial="C3").select()

    def test_selected_device_is_used_afterwards(self):
        seen = []

        def run(cmd, **k):
            seen.append(cmd)
            return result((HEADER + "A1\tdevice\n").encode())

        adb = Adb("adb", run=run)
        adb.select()
        adb.shell("id")
        self.assertEqual(seen[-1], ["adb", "-s", "A1", "shell", "id"])


class Shell(unittest.TestCase):
    def test_shell_quotes_every_argument(self):
        seen = []
        Adb("adb", run=lambda cmd, **k: seen.append(cmd) or result()).shell("ls", "/a b/'88 $(id)")
        self.assertEqual(seen[0], ["adb", "shell", "ls '/a b/'\"'\"'88 $(id)'"])

    def test_shell_strips_carriage_returns(self):
        self.assertEqual(Adb("adb", run=lambda *a, **k: result(b"a\r\nb\r\n")).shell("x"), "a\nb\n")

    def test_exec_out_keeps_bytes(self):
        self.assertEqual(Adb("adb", run=lambda *a, **k: result(b"\r\n\x00")).exec_out("x"), b"\r\n\x00")

    def test_stdin_is_closed(self):
        seen = {}
        Adb("adb", run=lambda cmd, **k: seen.update(k) or result()).shell("x")
        self.assertEqual(seen["stdin"], subprocess.DEVNULL)

    def test_timeout_becomes_handheld_error(self):
        def run(cmd, **k):
            raise subprocess.TimeoutExpired(cmd, 30)

        with self.assertRaisesRegex(HandheldError, "stopped answering"):
            Adb("adb", run=run).shell("x")

    def test_lost_device_becomes_handheld_error(self):
        for err in (b"adb: device 'A1' not found", b"error: no devices/emulators found", b"adb.exe: device offline", b"error: closed"):
            with self.subTest(err=err), self.assertRaisesRegex(HandheldError, "(?i)cable"):
                Adb("adb", run=lambda *a, **k: result(err=err, code=1)).shell("x")

    def test_failing_command_on_console_is_not_a_lost_device(self):
        out = result(b"", b"ls: /x: No such file or directory", 1)
        self.assertEqual(Adb("adb", run=lambda *a, **k: out).shell("ls", "/x"), "")

    def test_silent_drop_is_a_lost_connection(self):
        with self.assertRaisesRegex(HandheldError, "(?i)cable"):
            Adb("adb", run=lambda *a, **k: result(code=255)).shell("pidof", "x")

    def test_checked_command_reports_stderr(self):
        for out in (result(err=b"java.lang.SecurityException: INJECT_EVENTS", code=255),
                    result(b"Starting: Intent", b"Error: Activity class {a/b} does not exist.")):
            with self.subTest(out=out), self.assertRaisesRegex(HandheldError, "SecurityException|does not exist"):
                Adb("adb", run=lambda *a, **k: out).shell("x", check=True)

    def test_checked_command_accepts_warnings(self):
        out = result(b"Starting", b"Warning: Activity not started, intent has been delivered to currently running top-most instance.")
        self.assertIn("Starting", Adb("adb", run=lambda *a, **k: out).shell("x", check=True))

    def test_adb_server_failure_is_not_a_missing_console(self):
        out = result(err=b"error: cannot connect to daemon at tcp:5037: Connection refused", code=1)
        with self.assertRaisesRegex(HandheldError, "cannot connect to daemon"):
            Adb("adb", run=lambda *a, **k: out).devices()

    def test_adb_that_cannot_start(self):
        def run(cmd, **k):
            raise PermissionError("denied")

        with self.assertRaisesRegex(HandheldError, "could not run"):
            Adb("adb", run=run).shell("x")


class CommandLine(unittest.TestCase):
    def run_cli(self, *args, listing=""):
        out, err = io.StringIO(), io.StringIO()
        adb = Adb("adb", run=lambda *a, **k: result((HEADER + listing).encode()))
        with mock.patch("handheld.make_adb", return_value=adb), redirect_stdout(out), redirect_stderr(err):
            code = handheld.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_one_device_hides_serial(self):
        code, out, _ = self.run_cli("look", "devices", listing="SECRET1\tdevice model:AYN_Thor\n")
        self.assertEqual(code, 0)
        self.assertIn("AYN_Thor", out)
        self.assertNotIn("SECRET1", out)

    def test_two_devices_show_serials(self):
        _, out, _ = self.run_cli("look", "devices", listing="A1\tdevice model:X\nB2\tdevice model:Y\n")
        self.assertIn("A1", out)
        self.assertIn("B2", out)

    def test_errors_are_messages_not_tracebacks(self):
        code, _, err = self.run_cli("look", "devices")
        self.assertEqual(code, 1)
        self.assertIn("USB debugging", err)
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
