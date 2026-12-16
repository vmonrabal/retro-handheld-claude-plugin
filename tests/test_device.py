import io
import json
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import support
import handheld
from fake_adb import FakeAdb
from handheld_lib.adb import HandheldError
from handheld_lib.device import load_profiles, match_profile, read_info

DEVICES = support.PLUGIN / "devices"
THOR = {
    "getprop ro.product.manufacturer": "AYN\n",
    "getprop ro.product.model": "AYN Thor\n",
    "getprop ro.build.version.release": "13\n",
    "getprop ro.build.version.sdk": "33\n",
    "getprop ro.soc.model": "SM8550\n",
    "cat /proc/meminfo": "MemTotal:        7654321 kB\nMemFree: 1 kB\n",
    "ls /storage": "1234-ABCD\nemulated\nself\n",
    "pm list packages": "package:com.retroarch.aarch64\npackage:info.cemu.cemu\n",
}


class Info(unittest.TestCase):
    def test_reads_props_and_memory(self):
        info = read_info(FakeAdb(THOR))
        self.assertEqual((info["manufacturer"], info["model"], info["android"], info["sdk"]), ("AYN", "AYN Thor", "13", 33))
        self.assertEqual((info["soc"], info["ram_gb"]), ("SM8550", 8))

    def test_memory_rounds_up_to_the_marketed_size(self):
        for kb, gb in ((2900000, 3), (3700000, 4), (5700000, 6), (11300000, 12), (15600000, 16)):
            with self.subTest(kb=kb):
                info = read_info(FakeAdb({**THOR, "cat /proc/meminfo": f"MemTotal: {kb} kB\n"}))
                self.assertEqual(info["ram_gb"], gb)

    def test_lists_removable_volume_separately(self):
        self.assertEqual(read_info(FakeAdb(THOR))["volumes"], ["1234-ABCD"])

    def test_lists_packages(self):
        self.assertEqual(read_info(FakeAdb(THOR))["packages"], ["com.retroarch.aarch64", "info.cemu.cemu"])

    def test_linux_handheld_is_refused(self):
        with self.assertRaisesRegex(HandheldError, "Android"):
            read_info(FakeAdb({"getprop": ""}))


class Profiles(unittest.TestCase):
    def setUp(self):
        self.profiles = load_profiles(DEVICES)

    def test_matches_thor_case_insensitively(self):
        for model in ("AYN Thor", "ayn thor", "Thor"):
            with self.subTest(model=model):
                self.assertEqual(match_profile({"manufacturer": "ayn", "model": model}, self.profiles)["id"], "ayn-thor")

    def test_unknown_console_returns_none(self):
        self.assertIsNone(match_profile({"manufacturer": "AYANEO", "model": "Pocket"}, self.profiles))

    def test_same_maker_other_model_returns_none(self):
        self.assertIsNone(match_profile({"manufacturer": "AYN", "model": "Odin2"}, self.profiles))

    def test_every_profile_has_required_keys(self):
        for profile in self.profiles:
            with self.subTest(profile=profile.get("id")):
                self.assertEqual(set(profile), {"id", "name", "status", "match", "displays", "notes_file"})
                self.assertIn(profile["status"], ("tested", "experimental"))
                self.assertTrue((DEVICES / profile["notes_file"]).is_file())

    def test_no_profile_contains_a_card_id(self):
        for file in DEVICES.iterdir():
            self.assertNotRegex(file.read_text(encoding="utf-8"), r"\b[0-9A-F]{4}-[0-9A-F]{4}\b")


class LookInfo(unittest.TestCase):
    def run_cli(self, replies, *args):
        adb = FakeAdb(replies)
        adb.serial = "SECRET1"
        adb.select = lambda: None
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("handheld.make_adb", return_value=adb), redirect_stdout(out), redirect_stderr(err):
            code = handheld.main(["look", "info", *args])
        return code, out.getvalue() + err.getvalue()

    def test_info_output_hides_serial(self):
        for flag in ((), ("--json",)):
            _, out = self.run_cli(THOR, *flag)
            self.assertNotIn("SECRET1", out)

    def test_info_names_the_profile_and_its_notes(self):
        _, out = self.run_cli(THOR)
        self.assertIn("AYN Thor (experimental)", out)
        self.assertIn("ayn-thor.md", out)

    def test_info_says_unknown_console_is_untested(self):
        _, out = self.run_cli({**THOR, "getprop ro.product.manufacturer": "AYANEO\n", "getprop ro.product.model": "Pocket\n"})
        self.assertRegex(out, "(?i)not been tested")

    def test_json_is_valid(self):
        _, out = self.run_cli(THOR, "--json")
        self.assertEqual(json.loads(out)["profile"], "ayn-thor")


if __name__ == "__main__":
    unittest.main()
