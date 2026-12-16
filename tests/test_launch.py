import io
import json
import shlex
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support
import handheld
from fake_adb import PNG, FakeAdb, failure
from handheld_lib import launch as L
from handheld_lib.adb import HandheldError

ROMS = "/storage/1234-ABCD/Roms"
RA = "com.retroarch.aarch64"
DISPLAYS = (support.FIXTURES / "displays.txt").read_text(encoding="utf-8")
FRONT = "  topResumedActivity=ActivityRecord{1a2b u0 %s/.Main} t9}\n"
HISTORY = "      * Hist  #0: ActivityRecord{3c4d u0 %s/.Game} t8}\n"

NATIVE = """--------- beginning of crash
12-16 10:00:03.000  900  950 F libc    : Fatal signal 11 (SIGSEGV), code 1 in tid 950 (RenderThread), pid 900 (m.retroarch)
12-16 10:00:03.100  990  990 F DEBUG   : *** *** *** *** *** ***
12-16 10:00:03.100  990  990 F DEBUG   : Build fingerprint: 'x'
12-16 10:00:03.100  990  990 F DEBUG   : pid: 900, tid: 950, name: RenderThread  >>> %s <<<
12-16 10:00:03.100  990  990 F DEBUG   : signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0
""" + "".join(f"12-16 10:00:03.100  990  990 F DEBUG   :     x{n}  0000 x{n+1} 0000\n" for n in range(40)) + """12-16 10:00:03.100  990  990 F DEBUG   : backtrace:
12-16 10:00:03.100  990  990 F DEBUG   :       #00 pc 0001  /vendor/lib64/egl/libGLESv2_adreno.so (glDraw+1)
12-16 10:00:03.100  990  990 F DEBUG   :       #01 pc 0002  /data/app/libmain.so
"""


def console(package=RA, running="4242\n", front=None, before=None, **extra):
    front = front or package
    return FakeAdb({
        f"pm path {package}": f"package:/data/app/{package}/base.apk\n",
        "ls -d": "found\n",
        "date": "12-16 10:00:00.000\n",
        f"pidof {package}": ["", running],  # closed before the launch
        "dumpsys activity activities": [FRONT % (before or "org.es_de.frontend"), FRONT % front],
        "dumpsys display": DISPLAYS,
        "screencap": PNG,
        **extra,
    })


class Uri(unittest.TestCase):
    def test_saf_uri_on_card(self):
        self.assertEqual(
            L.saf_uri(f"{ROMS}/naomi2/a b.zip", ROMS, "naomi2"),
            "content://com.android.externalstorage.documents/tree/1234-ABCD%3ARoms%2Fnaomi2"
            "/document/1234-ABCD%3ARoms%2Fnaomi2%2Fa%20b.zip",
        )

    def test_saf_uri_on_internal_storage(self):
        for root in ("/storage/emulated/0", "/sdcard"):
            with self.subTest(root=root):
                self.assertIn("/tree/primary%3AROMs%2Fgc/document/primary%3AROMs%2Fgc%2Fx.rvz",
                              L.saf_uri(f"{root}/ROMs/gc/x.rvz", f"{root}/ROMs", "gc"))

    def test_mixed_internal_paths(self):
        self.assertIn("primary%3AROMs", L.saf_uri("/sdcard/ROMs/gc/x.rvz", "/storage/emulated/0/ROMs", "gc"))

    def test_accents_are_utf8(self):
        self.assertIn("Pok%C3%A9mon", L.saf_uri(f"{ROMS}/nds/Pokémon.nds", ROMS, "nds"))

    def test_game_outside_roms_is_refused(self):
        for path in ("/sdcard/Download/x.zip", f"{ROMS}/nds/../../x.zip", f"{ROMS}/snes/x.zip", f"{ROMS}/nds"):
            with self.subTest(path=path), self.assertRaisesRegex(HandheldError, "not inside"):
                L.saf_uri(path, ROMS, "nds")


class Commands(unittest.TestCase):
    def build(self, emulator, name="x.zip", system="snes", core=None, **k):
        launcher = L.LAUNCHERS[emulator]
        return L.build_command(emulator, f"{ROMS}/{system}/{name}", ROMS, system, core, launcher["components"][0].split("/")[0], **k)

    def test_retroarch_command(self):
        self.assertEqual(self.build("retroarch", "Game.sfc", core="snes9x"), [
            "am", "start", "-n", f"{RA}/com.retroarch.browser.retroactivity.RetroActivityFuture",
            "--es", "ROM", f"{ROMS}/snes/Game.sfc",
            "--es", "LIBRETRO", f"/data/data/{RA}/cores/snes9x_libretro_android.so",
            "--es", "CONFIGFILE", f"/storage/emulated/0/Android/data/{RA}/files/retroarch.cfg",
        ])

    def test_retroarch_needs_a_core(self):
        with self.assertRaisesRegex(HandheldError, "core"):
            self.build("retroarch")

    def test_duckstation_does_not_resume(self):
        command = self.build("duckstation", "x.chd", "psx")
        self.assertEqual(command[4:7], ["--ez", "resumeState", "false"])
        self.assertIn("--activity-clear-task", command)

    def test_vita_uses_the_title_id(self):
        self.assertEqual(self.build("vita3k", "WipEout.psvita", "psvita", inject="PCSF00007")[-3:],
                         ["--esa", "AppStartParameters", "-r,PCSF00007"])

    def test_hostile_names_stay_one_argument(self):
        for name in ("'88 Games.zip", "a$(reboot).zip", "Pokémon [x] & y.zip", 'say "hi"; ls.zip', "Virtua Striker 4 Ver.2006 [x].zip"):
            with self.subTest(name=name):
                command = self.build("retroarch", name, core="fbneo")
                self.assertIn(f"{ROMS}/snes/{name}", command)
                self.assertEqual(shlex.split(shlex.join(command)), command)

    def test_every_launcher_builds(self):
        for key in L.LAUNCHERS:
            with self.subTest(key=key):
                command = self.build(key, core="x", inject="PCSF00007")
                self.assertEqual(command[:3], ["am", "start", "-n"])
                self.assertNotRegex(" ".join(command), r"[{}]")


class Systems(unittest.TestCase):
    def test_every_system_names_a_known_launcher(self):
        for name, system in L.SYSTEMS.items():
            with self.subTest(name=name):
                self.assertIn(system["emulator"], L.LAUNCHERS)
                self.assertGreaterEqual(system["wait"], 15)

    def test_retroarch_systems_have_a_core(self):
        for name, system in L.SYSTEMS.items():
            with self.subTest(name=name):
                self.assertEqual(system["emulator"] == "retroarch", bool(system.get("core")))

    def test_slow_systems_wait_longer(self):
        self.assertEqual([L.SYSTEMS[s]["wait"] for s in ("snes", "switch", "mame", "naomi")], [15, 40, 45, 70])


class Launch(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("handheld_lib.launch.time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def launch(self, adb, system="snes", name="x.sfc", **k):
        return L.launch(adb, system, f"{ROMS}/{system}/{name}", ROMS, out=self.out, **k)

    def started(self, adb):
        return [c for c in adb.calls if c.startswith("am start")]

    def test_collects_evidence_from_both_screens(self):
        evidence = self.launch(console())
        self.assertTrue(evidence.running)
        self.assertEqual(len(evidence.captures), 2)
        self.sleep.assert_called_with(15)

    def test_missing_emulator_is_named(self):
        adb = console(**{f"pm path {RA}": ""})
        with self.assertRaisesRegex(HandheldError, "RetroArch"):
            self.launch(adb)
        self.assertEqual(self.started(adb), [])

    def test_second_choice_package_is_used(self):
        adb = console("com.retroarch", **{f"pm path {RA}": "", "pm path com.retroarch.ra32": ""})
        self.launch(adb)
        self.assertIn("-n com.retroarch/com.retroarch.browser", self.started(adb)[0])

    def test_missing_game(self):
        adb = console(**{"ls -d": ""})
        with self.assertRaisesRegex(HandheldError, "There is no game"):
            self.launch(adb)
        self.assertEqual(self.started(adb), [])

    def test_unknown_system_asks_for_an_emulator(self):
        with self.assertRaisesRegex(HandheldError, "--emulator"):
            self.launch(console(), system="zx81")

    def test_unknown_emulator(self):
        with self.assertRaisesRegex(HandheldError, "duckstation"):
            self.launch(console(), emulator="nope")

    def test_other_emulator_does_not_inherit_the_core(self):
        with self.assertRaisesRegex(HandheldError, "core"):
            self.launch(console(), system="psx", emulator="retroarch")

    def test_start_error_is_reported(self):
        adb = console(**{"am start": failure("Error: Activity class does not exist.", 0, "Starting: Intent")})
        with self.assertRaisesRegex(HandheldError, "does not exist"):
            self.launch(adb)

    def test_app_that_died_is_not_running(self):
        crash = "12-16 10:00:03.000 1 1 F libc : Fatal signal 11 (SIGSEGV)\n"
        evidence = self.launch(console(running="", front="org.es_de.frontend", **{"logcat": crash}))
        self.assertFalse(evidence.running)
        self.assertIn("Fatal signal 11", evidence.crashes[0])
        self.assertIn("not identified", evidence.crashes[0])

    def test_crash_names_the_library(self):
        crashes = "\n".join(self.launch(console(logcat=NATIVE % RA)).crashes)
        self.assertIn("libGLESv2_adreno.so", crashes)
        self.assertIn("Fatal signal 11", crashes)
        self.assertNotIn("x12 ", crashes)

    def test_crash_of_another_app_is_ignored(self):
        for other in ("com.other.app", RA + ".extra"):
            with self.subTest(other=other):
                self.assertEqual(self.launch(console(logcat=NATIVE % other)).crashes, [])

    def test_java_crash(self):
        log = "".join(f"12-16 10:00:03.000 1 1 E AndroidRuntime: {x}\n" for x in (
            "FATAL EXCEPTION: main", f"Process: {RA}, PID: 900", "java.lang.OutOfMemoryError: no memory", "\tat a.b.c(X.java:1)"))
        self.assertIn("OutOfMemoryError", "\n".join(self.launch(console(logcat=log)).crashes))

    def test_failed_capture_keeps_the_evidence(self):
        evidence = self.launch(console(**{"screencap -d 2002": b"", "logcat": NATIVE % RA}))
        self.assertEqual(len(evidence.captures), 1)
        self.assertTrue(evidence.running and evidence.crashes)
        self.assertIn("display 4", evidence.problems[0])

    def test_older_android_names_the_front_app_differently(self):
        for label in ("mResumedActivity: ", "  ResumedActivity: "):
            old = f"    {label}ActivityRecord{{1a2b u0 {RA}/.Main t9}}\n"
            with self.subTest(label=label):
                self.assertTrue(self.launch(console(**{"dumpsys activity activities": ["", old]})).in_front)

    def test_suspended_game_is_not_lost(self):
        suspended = FRONT % "org.es_de.frontend" + HISTORY % RA
        adb = console(**{f"pidof {RA}": "4242\n", "dumpsys activity activities": suspended})
        with self.assertRaisesRegex(HandheldError, "(?s)RetroArch.*--replace"):
            self.launch(adb)
        self.assertFalse([c for c in adb.calls if c.startswith(("am", "input"))])

    def test_process_without_a_screen_is_not_a_game(self):
        # Android's Files app starts every emulator that shares its folders, without opening it.
        adb = console(**{f"pidof {RA}": "4242\n"})
        self.launch(adb)
        self.assertEqual(len(self.started(adb)), 1)

    def test_lost_cable_is_not_a_closed_app(self):
        with self.assertRaisesRegex(HandheldError, "(?i)cable"):
            self.launch(console(running=failure("", 255)))

    def test_other_app_in_front_is_reported(self):
        evidence = self.launch(console(front="com.android.documentsui"))
        self.assertFalse(evidence.in_front)
        self.assertIn("com.android.documentsui", evidence.foreground)

    def test_app_on_either_screen_counts_as_in_front(self):
        both = FRONT % "com.android.launcher3" + FRONT % RA
        evidence = self.launch(console(**{"dumpsys activity activities": ["", both]}))
        self.assertTrue(evidence.in_front)

    def test_log_is_never_cleared_and_starts_at_launch(self):
        adb = console()
        self.launch(adb)
        logs = [c for c in adb.calls if c.startswith("logcat")]
        self.assertEqual(logs, ["logcat -b crash -d -T '12-16 10:00:00.000'"])

    def test_running_game_is_not_lost(self):
        adb = console(before="com.github.stenzek.duckstation")
        with self.assertRaisesRegex(HandheldError, "(?s)DuckStation.*--replace"):
            self.launch(adb)
        self.assertFalse([c for c in adb.calls if c.startswith(("am", "input"))])

    def test_replace_allows_it(self):
        adb = console(before="com.github.stenzek.duckstation")
        self.launch(adb, replace=True)
        self.assertEqual(len(self.started(adb)), 1)

    def test_vita_reads_the_title_id_file(self):
        adb = console("org.vita3k.emulator", **{"cat": "PCSF00007\n"})
        self.launch(adb, "psvita", "WipEout.psvita")
        self.assertIn("-r,PCSF00007", self.started(adb)[0])

    def test_vita_refuses_a_bad_title_id(self):
        adb = console("org.vita3k.emulator", **{"cat": "\n"})
        with self.assertRaisesRegex(HandheldError, "Title ID"):
            self.launch(adb, "psvita", "WipEout.psvita")


class CommandLine(unittest.TestCase):
    def run_cli(self, adb, *args):
        adb.select = lambda: None
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("handheld.make_adb", return_value=adb), mock.patch("handheld_lib.launch.time.sleep"), \
                redirect_stdout(out), redirect_stderr(err):
            code = handheld.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def test_output_never_says_works(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = self.run_cli(console(), "do", "launch", "snes", f"{ROMS}/snes/x.sfc", "--roms", ROMS, "--out", d)
        self.assertEqual(code, 0)
        self.assertNotIn("works", out.lower())
        self.assertIn("look at the captures", out.lower())

    def test_dead_app_is_called_not_running(self):
        with tempfile.TemporaryDirectory() as d:
            _, out = self.run_cli(console(running=""), "do", "launch", "snes", f"{ROMS}/snes/x.sfc", "--roms", ROMS, "--out", d)
        self.assertIn("NOT running", out)

    def test_hand_over_is_not_called_running_alone(self):
        with tempfile.TemporaryDirectory() as d:
            _, out = self.run_cli(console(front="com.android.documentsui"), "do", "launch", "snes", f"{ROMS}/snes/x.sfc",
                                  "--roms", ROMS, "--out", d)
        self.assertRegex(out.splitlines()[0], "NOT in front.*com.android.documentsui")

    def test_paths_rewritten_by_git_bash(self):
        for path in ("C:/Program Files/Git/storage/1234-ABCD/Roms", "D:\\Git\\storage/1234-ABCD/Roms", ROMS):
            with self.subTest(path=path):
                self.assertEqual(handheld.console_path(path), ROMS)
        self.assertEqual(handheld.console_path("C:/Program Files/Git/sdcard/ROMs"), "/sdcard/ROMs")
        args = handheld.build_parser().parse_args(["look", "games", "snes", "--roms", "C:/Program Files/Git/storage/1234-ABCD/Roms"])
        self.assertEqual(args.roms, ROMS)

    def test_games_lists_playable_files_only(self):
        listing = "\n".join(f"{ROMS}/psx/{n}" for n in ("B.chd", "A.cue", "A.bin", "notes.txt", "gamelist.xml", ".hidden")) + "\n"
        _, out = self.run_cli(FakeAdb({"find": listing}), "look", "games", "psx", "--roms", ROMS)
        self.assertEqual(out.splitlines(), [f"{ROMS}/psx/A.cue", f"{ROMS}/psx/B.chd"])

    def test_games_filter(self):
        listing = f"{ROMS}/snes/Zelda.sfc\n{ROMS}/snes/Mario.sfc\n"
        _, out = self.run_cli(FakeAdb({"find": listing}), "look", "games", "snes", "--roms", ROMS, "--match", "zel")
        self.assertEqual(out.splitlines(), [f"{ROMS}/snes/Zelda.sfc"])

    def test_no_games(self):
        code, out = self.run_cli(FakeAdb(), "look", "games", "snes", "--roms", ROMS)
        self.assertEqual(code, 1)
        self.assertIn(f"{ROMS}/snes", out)

    def test_stop_takes_the_package_or_the_emulator_name(self):
        for app in (RA, "retroarch", "RetroArch"):
            with self.subTest(app=app):
                adb = FakeAdb({f"pm path {RA}": "package:/x.apk\n"})
                self.assertIn(f"Closed {RA}", self.run_cli(adb, "do", "stop", app)[1])
                self.assertIn(f"am force-stop {RA}", adb.calls)

    def test_stop_says_when_the_app_does_not_exist(self):
        adb = FakeAdb()
        code, err = self.run_cli(adb, "do", "stop", "com.example.nothing")
        self.assertEqual(code, 1)
        self.assertIn("com.example.nothing", err)
        self.assertFalse([c for c in adb.calls if c.startswith("am")])


if __name__ == "__main__":
    unittest.main()
