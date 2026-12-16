import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401
import handheld
from fake_adb import PNG, FakeAdb
from handheld_lib import progress

INFO = {
    "manufacturer": "AYN", "model": "AYN Thor", "android": "13", "sdk": 33, "soc": "X", "ram_gb": 8,
    "displays": [], "volumes": ["1234-ABCD"], "packages": ["com.private.app"],
}
HEADINGS = ["Console", "What I want to play", "Plan", "Done", "Evidence", "Pending", "Backups"]


class Progress(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_creates_files_with_headings(self):
        file = progress.init(self.folder, INFO)
        text = file.read_text(encoding="utf-8")
        self.assertEqual([line[3:] for line in text.splitlines() if line.startswith("## ")], HEADINGS)
        self.assertIn("AYN Thor", text)
        self.assertTrue((self.folder / "retro-handheld" / "captures").is_dir())

    def test_existing_progress_is_never_overwritten(self):
        file = progress.init(self.folder, INFO)
        file.write_text("mine", encoding="utf-8")
        progress.init(self.folder, INFO)
        self.assertEqual(file.read_text(encoding="utf-8"), "mine")

    def test_no_card_id_or_app_list_written(self):
        text = progress.init(self.folder, INFO).read_text(encoding="utf-8")
        self.assertNotIn("1234-ABCD", text)
        self.assertNotIn("com.private.app", text)

    def test_gitignore_ignores_everything(self):
        progress.init(self.folder, INFO)
        self.assertEqual((self.folder / "retro-handheld" / ".gitignore").read_text().strip(), "*")


class CommandLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def run_cli(self, *args):
        adb = FakeAdb({"getprop": "33", "screencap": PNG})
        adb.select = lambda: None
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("handheld.make_adb", return_value=adb), mock.patch("handheld_lib.screen.time.sleep"), \
                redirect_stdout(out), redirect_stderr(err):
            code = handheld.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def test_look_progress_without_file_says_start(self):
        code, out = self.run_cli("look", "progress")
        self.assertEqual(code, 0)
        self.assertIn("No setup in progress", out)

    def test_init_then_look(self):
        self.run_cli("do", "progress-init")
        _, out = self.run_cli("look", "progress")
        self.assertIn("## Pending", out)

    def test_captures_go_to_the_progress_folder(self):
        self.run_cli("do", "progress-init")
        self.run_cli("look", "screen")
        self.assertEqual(len(list(Path("retro-handheld/captures").glob("*.png"))), 1)


if __name__ == "__main__":
    unittest.main()
