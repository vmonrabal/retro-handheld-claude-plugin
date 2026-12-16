import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support
import handheld
from fake_adb import PNG, FakeAdb, failure
from handheld_lib import screen
from handheld_lib.adb import HandheldError

XML = (support.FIXTURES / "two_screens.xml").read_text(encoding="utf-8")
DISPLAYS = (support.FIXTURES / "displays.txt").read_text(encoding="utf-8")
DUMP = "cat /data/local/tmp/handheld-ui.xml"


def console(**extra):
    return FakeAdb({DUMP: XML, "dumpsys display": DISPLAYS, "screencap": PNG, **extra})


class Base(unittest.TestCase):
    def setUp(self):
        self.adb = console()
        patcher = mock.patch("handheld_lib.screen.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def inputs(self, adb=None):
        return [c for c in (adb or self.adb).calls if c.startswith("input")]


class Displays(Base):
    def test_pairs_logical_and_physical(self):
        found = screen.list_displays(self.adb)
        self.assertEqual([(d.logical, d.physical, d.role) for d in found], [(0, "1001", "main"), (4, "2002", "second")])

    def test_size_follows_rotation(self):
        self.assertEqual(screen.list_displays(self.adb)[0].size, (1920, 1080))

    def test_unreadable_list_falls_back_to_one_screen(self):
        found = screen.list_displays(FakeAdb({"dumpsys display": "nothing useful"}))
        self.assertEqual([(d.logical, d.physical, d.role) for d in found], [(0, "", "main")])


class Controls(Base):
    def test_parses_both_windows(self):
        self.assertEqual({c.display for c in screen.read_controls(self.adb)}, {0, 4})

    def test_status_bar_is_left_out(self):
        self.assertNotIn("12:34", [c.text for c in screen.read_controls(self.adb)])

    def test_unescapes_text(self):
        self.assertIn("Dungeons & Dragons", [c.text for c in screen.read_controls(self.adb)])

    def test_reads_checked(self):
        self.assertEqual([c.text for c in screen.read_controls(self.adb) if c.checked], ["Show FPS"])

    def test_exact_match_beats_partial(self):
        self.assertEqual([c.text for c in screen.find(screen.read_controls(self.adb), "save")], ["Save"])

    def test_matches_description_and_id(self):
        controls = screen.read_controls(self.adb)
        self.assertEqual(screen.find(controls, "More options")[0].id, "demo:id/menu_button")
        self.assertEqual(screen.find(controls, "menu_button")[0].desc, "More options")

    def test_label_inside_its_button_counts_once(self):
        self.assertEqual(len(screen.find(screen.read_controls(self.adb), "Library")), 1)

    def test_empty_dump_retries_then_explains(self):
        adb = console(**{DUMP: ""})
        with self.assertRaisesRegex(HandheldError, "(?i)capture"):
            screen.read_controls(adb)
        self.assertEqual(len([c for c in adb.calls if c.startswith("uiautomator")]), 4)

    def test_sleeping_console_says_so_without_retrying(self):
        adb = console(**{DUMP: "", "dumpsys power": "  mWakefulness=Asleep\n"})
        with self.assertRaisesRegex(HandheldError, "(?i)asleep.*do wake"):
            screen.read_controls(adb)
        self.assertEqual(len([c for c in adb.calls if c.startswith("uiautomator")]), 1)

    def test_stale_dump_is_removed_first(self):
        screen.read_controls(self.adb)
        self.assertEqual(self.adb.calls[0], "rm -f /data/local/tmp/handheld-ui.xml")

    def test_broken_dump_retries(self):
        adb = console(**{DUMP: ["<displays><display", XML]})
        self.assertTrue(screen.read_controls(adb))

    def test_dump_without_window_list(self):
        plain = '<hierarchy rotation="0"><node text="Only" resource-id="" package="demo" content-desc="" checked="false" bounds="[0,0][10,10]" /></hierarchy>'
        self.assertEqual([(c.text, c.display) for c in screen.read_controls(console(**{DUMP: plain}))], [("Only", 0)])


class Press(Base):
    def test_presses_the_centre(self):
        screen.press(self.adb, "Save")
        self.assertEqual(self.inputs(), ["input -d 0 tap 200 350"])

    def test_ambiguous_press_lists_and_does_nothing(self):
        with self.assertRaisesRegex(HandheldError, "2 matches"):
            screen.press(self.adb, "Settings")
        self.assertEqual(self.inputs(), [])

    def test_index_resolves_ambiguity(self):
        screen.press(self.adb, "Settings", index=2)
        self.assertEqual(self.inputs(), ["input -d 4 tap 300 650"])

    def test_display_resolves_ambiguity(self):
        screen.press(self.adb, "Settings", display=4)
        self.assertEqual(self.inputs(), ["input -d 4 tap 300 650"])

    def test_index_out_of_range(self):
        for index in (0, 3):
            with self.subTest(index=index), self.assertRaisesRegex(HandheldError, "between 1 and 2"):
                screen.press(self.adb, "Settings", index=index)
        self.assertEqual(self.inputs(), [])

    def test_missing_text_reports_what_is_visible(self):
        with self.assertRaisesRegex(HandheldError, "(?s)Nope.*Save state"):
            screen.press(self.adb, "Nope")

    def test_partial_match_is_never_pressed_alone(self):
        for query in ("Dungeons", "state", "menu"):
            with self.subTest(query=query), self.assertRaisesRegex(HandheldError, "(?s)exact.*--index 1"):
                screen.press(self.adb, query)
        self.assertEqual(self.inputs(), [])

    def test_partial_match_with_index(self):
        screen.press(self.adb, "Dungeons", index=1)
        self.assertEqual(self.inputs(), ["input -d 0 tap 600 150"])

    def test_failed_press_is_an_error(self):
        adb = console(input=failure("java.lang.SecurityException: Injecting input events requires permission", 255))
        with self.assertRaisesRegex(HandheldError, "SecurityException"):
            screen.press(adb, "Save")

    def test_overlapping_controls_that_are_not_nested_are_both_listed(self):
        node = '<node text="Delete" resource-id="" package="demo" content-desc="" checked="false" bounds="%s" />'
        xml = f'<hierarchy>{node % "[0,0][500,500]"}{node % "[100,100][200,200]"}</hierarchy>'
        with self.assertRaisesRegex(HandheldError, "2 matches"):
            screen.press(console(**{DUMP: xml}), "Delete")

    def test_empty_text_is_refused(self):
        with self.assertRaises(HandheldError):
            screen.press(self.adb, " ")


class Capture(Base):
    def test_capture_uses_physical_id(self):
        with tempfile.TemporaryDirectory() as d:
            out = screen.capture(self.adb, screen.list_displays(self.adb)[1], Path(d) / "x" / "second.png")
            self.assertEqual(out.read_bytes(), PNG)
        self.assertIn("screencap -d 2002 -p", self.adb.calls)

    def test_single_screen_console(self):
        adb = FakeAdb({"dumpsys display": "", "screencap": PNG})
        with tempfile.TemporaryDirectory() as d:
            screen.capture(adb, screen.list_displays(adb)[0], Path(d) / "main.png")
        self.assertIn("screencap -p", adb.calls)

    def test_capture_rejects_non_png(self):
        adb = console(screencap=b"error")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(HandheldError, "capture"):
                screen.capture(adb, screen.list_displays(adb)[0], Path(d) / "main.png")
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_warning_before_the_image_is_dropped(self):
        adb = console(screencap=b"[Warning] Multiple displays were found\n" + PNG)
        with tempfile.TemporaryDirectory() as d:
            out = screen.capture(adb, screen.list_displays(adb)[0], Path(d) / "main.png")
            self.assertEqual(out.read_bytes(), PNG)


class Input(Base):
    def test_scroll_down_moves_content_up_within_the_screen(self):
        screen.scroll(self.adb, "down", display=4)
        self.assertEqual(self.inputs(), ["input -d 4 swipe 620 756 620 324 300"])

    def test_scroll_up_is_the_opposite(self):
        screen.scroll(self.adb, "up")
        self.assertEqual(self.inputs(), ["input -d 0 swipe 960 324 960 756 300"])

    def test_scroll_on_unknown_display(self):
        with self.assertRaisesRegex(HandheldError, "display 7"):
            screen.scroll(self.adb, "down", display=7)

    def test_keys(self):
        screen.key(self.adb, "back")
        screen.key(self.adb, "a")
        self.assertEqual(self.inputs(), ["input -d 0 keyevent 4", "input -d 0 keyevent 96"])

    def test_wake(self):
        screen.wake(self.adb)
        self.assertEqual(self.inputs(), ["input keyevent 224"])


class CommandLine(Base):
    def run_cli(self, *args):
        self.adb.select = lambda: None
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("handheld.make_adb", return_value=self.adb), redirect_stdout(out), redirect_stderr(err):
            code = handheld.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def test_look_screen_captures_all_and_lists_controls(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = self.run_cli("look", "screen", "--out", d)
            self.assertEqual(len(list(Path(d).glob("*.png"))), 2)
        self.assertEqual(code, 0)
        self.assertIn("Save state", out)
        self.assertIn("[on] Show FPS", out)
        self.assertEqual(self.inputs(), [])

    def test_look_screen_still_captures_without_controls(self):
        self.adb = console(**{DUMP: ""})
        with tempfile.TemporaryDirectory() as d:
            code, out = self.run_cli("look", "screen", "--out", d)
            self.assertEqual(len(list(Path(d).glob("*.png"))), 2)
        self.assertEqual(code, 0)

    def test_one_failed_capture_keeps_the_other(self):
        self.adb = console(**{"screencap -d 2002": b""})
        with tempfile.TemporaryDirectory() as d:
            code, out = self.run_cli("look", "screen", "--out", d)
            self.assertEqual(len(list(Path(d).glob("*.png"))), 1)
        self.assertEqual(code, 0)
        self.assertIn("display 4", out)
        self.assertIn("Save state", out)

    def test_do_press(self):
        code, _ = self.run_cli("do", "press", "Save")
        self.assertEqual((code, self.inputs()), (0, ["input -d 0 tap 200 350"]))

    def test_info_lists_displays(self):
        self.adb.replies.update({"getprop ro.build.version.sdk": "33"})
        _, out = self.run_cli("look", "info")
        self.assertIn("1920x1080", out)
        self.assertNotIn("1001", out)


if __name__ == "__main__":
    unittest.main()
