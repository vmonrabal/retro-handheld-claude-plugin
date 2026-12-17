import re
import shlex
import unittest

import support
import handheld

SKILLS = support.PLUGIN / "skills"
ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"
DESCRIPTIONS = {
    "check-roms": "Check game files on the computer before copying them to a retro handheld. Use when arcade games "
    "(FinalBurn Neo, CPS, Neo Geo, MAME) may be incomplete or need a parent or BIOS, when disc images may be missing "
    "tracks, or to rebuild broken arcade sets from other files the owner has.",
    "connect": "Connect an Android retro handheld to this computer over USB and find out why it is not detected. "
    "Use when setting up USB debugging or ADB, or when the console shows as missing, unauthorized or offline.",
    "scrape": "Put covers and other artwork on a retro handheld for ES-DE, using the images already on the computer "
    "first and libretro-thumbnails for the rest. Use when the games in the frontend have no covers, or after copying "
    "new games.",
    "start": "Plan and begin setting up an Android retro handheld such as an AYN Thor, or resume a setup already in "
    "progress. Use when someone has a new handheld, asks where to begin, or wants to continue.",
    "test": "Launch games on a connected Android retro handheld, look at the screen and explain failures. Use when "
    "checking that systems work, or when a game shows a black screen, closes, has no controls or runs slowly.",
}
PRIVATE = re.compile(r"/home/\w|/mnt/[d-z]/|gmail|\b[0-9A-F]{4}-[0-9A-F]{4}\b")


def skill_files():
    return sorted(SKILLS.glob("*/SKILL.md"))


def front(text):
    return dict(re.findall(r"^([\w-]+): (.*)$", text.split("---\n")[1], re.M))


class Skills(unittest.TestCase):
    def each(self):
        files = skill_files()
        self.assertTrue(files)
        for file in files:
            with self.subTest(skill=file.parent.name):
                yield file.parent.name, file.read_text(encoding="utf-8")

    def test_descriptions(self):
        found = {name: front(text)["description"].strip('"') for name, text in self.each()}
        self.assertEqual(found, DESCRIPTIONS)

    def test_frontmatter_starts_on_line_one_and_names_match(self):
        for name, text in self.each():
            self.assertTrue(text.startswith("---\n"))
            self.assertEqual(front(text)["name"], name)

    def test_short(self):
        for _, text in self.each():
            self.assertLess(len(text.splitlines()), 150)

    def test_only_reading_commands_are_preapproved(self):
        reading = {"check-roms": ["look", "check arcade", "check discs"], "scrape": ["look", "art plan"]}
        for name, text in self.each():
            rules = re.findall(r"Bash\(.*?\)", front(text)["allowed-tools"])
            commands = reading.get(name, ["look"])
            self.assertEqual(len(rules), 3 * len(commands))
            for rule in rules:
                self.assertRegex(rule, r'^Bash\((python3|python|py) "\$\{CLAUDE_PLUGIN_ROOT\}/scripts/handheld\.py" '
                                 r'(' + "|".join(commands) + r') \*\)$')

    def test_the_plugin_can_read_its_own_rules(self):
        for file, text in self.each():
            for folder in ("reference", "devices"):
                with self.subTest(skill=file, folder=folder):  # "//" marks an absolute path
                    self.assertIn(f"Read(/{ROOT_VAR}/{folder}/**)", front(text)["allowed-tools"])

    def test_safety_rules_are_linked(self):
        for _, text in self.each():
            self.assertIn(ROOT_VAR + "/reference/safety.md", text)

    def test_linked_files_exist(self):
        files = skill_files() + sorted((support.PLUGIN / "reference").glob("*.md"))
        for file in files:
            for path in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", file.read_text(encoding="utf-8")):
                with self.subTest(file=file.name, path=path):
                    self.assertTrue((support.PLUGIN / path.rstrip(".")).exists())

    def test_references_do_not_use_the_variable(self):
        # Claude Code fills it in inside SKILL.md only, not in files read later.
        for file in (support.PLUGIN / "reference").glob("*.md"):
            with self.subTest(file=file.name):
                self.assertNotIn(ROOT_VAR, file.read_text(encoding="utf-8"))

    def test_commands_in_the_text_exist(self):
        parser = handheld.build_parser()
        seen = 0
        files = skill_files() + sorted((support.PLUGIN / "reference").glob("*.md"))
        for file in files:
            for command in re.findall(r"`((?:look|do|check) [^`]+)`", file.read_text(encoding="utf-8")):
                with self.subTest(file=file.name, command=command):
                    seen += 1
                    group, name, *arguments = shlex.split(command)
                    groups = parser._subparsers._group_actions[0].choices
                    self.assertIn(name, groups[group]._subparsers._group_actions[0].choices)
                    if arguments:
                        parser.parse_args([group, name, *arguments])
        self.assertGreater(seen, 10)


class Privacy(unittest.TestCase):
    def test_no_personal_data_in_what_is_distributed(self):
        files = [f for f in support.PLUGIN.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
        for file in files + list(support.ROOT.glob("*.md")):
            with self.subTest(file=file.name):
                self.assertNotRegex(file.read_text(encoding="utf-8"), PRIVATE)


if __name__ == "__main__":
    unittest.main()
