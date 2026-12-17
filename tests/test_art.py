import unittest

import support  # noqa: F401
from fake_adb import FakeAdb
from handheld_lib import art

ROMS = "/sdcard/ROMs"
FILES = "\n".join([
    f"{ROMS}/snes/Super Metroid (Europe).sfc",
    f"{ROMS}/snes/systeminfo.txt",
    f"{ROMS}/psx/Alundra (Europe).chd",
    f"{ROMS}/psx/Parasite Eve.m3u/Parasite Eve (Disc 1).chd",
    f"{ROMS}/saturn/Guardian Heroes (Europe).cue",
    f"{ROMS}/saturn/Guardian Heroes (Europe) (Track 1).bin",
    f"{ROMS}/naomi/ikaruga.zip",
]) + "\n"
DIRS = "\n".join([
    f"{ROMS}/psx/Parasite Eve.m3u",
    f"{ROMS}/naomi/ikaruga",
]) + "\n"


def console(extra=None):
    replies = {
        f"find {ROMS} -mindepth 2 -maxdepth 2 -type f": FILES,
        f"find {ROMS} -mindepth 2 -maxdepth 2 -type d": DIRS,
    }
    replies.update(extra or {})
    return FakeAdb(replies)


class MediaName(unittest.TestCase):
    def test_file_loses_its_extension(self):
        self.assertEqual(art.media_name("Sonic (USA).chd", False), "Sonic (USA)")

    def test_folder_that_is_a_game_keeps_its_whole_name(self):
        self.assertEqual(art.media_name("Game.m3u", True), "Game.m3u")

    def test_plain_folder_is_not_a_game(self):
        self.assertIsNone(art.media_name("ikaruga", True))

    def test_text_files_are_not_games(self):
        self.assertIsNone(art.media_name("systeminfo.txt", False))


class ConsoleGames(unittest.TestCase):
    def test_lists_games_by_system(self):
        games = art.console_games(console(), ROMS)
        self.assertEqual(games["snes"], ["Super Metroid (Europe)"])
        self.assertEqual(games["psx"], ["Alundra (Europe)", "Parasite Eve.m3u"])
        self.assertEqual(games["saturn"], ["Guardian Heroes (Europe)"])
        self.assertEqual(games["naomi"], ["ikaruga"])

    def test_only_the_systems_asked_for(self):
        self.assertEqual(list(art.console_games(console(), ROMS, ["psx"])), ["psx"])


class ConsoleMedia(unittest.TestCase):
    def test_names_without_extension(self):
        folder = "/sdcard/ES-DE/downloaded_media/psx/covers"
        adb = FakeAdb({f"find {folder} -maxdepth 1 -type f": f"{folder}/Alundra (Europe).png\n{folder}/Parasite Eve.m3u.jpg\n"})
        self.assertEqual(art.console_media(adb, "/sdcard/ES-DE", "psx", "covers"), {"Alundra (Europe)", "Parasite Eve.m3u"})

    def test_missing_folder_is_empty(self):
        adb = FakeAdb({})
        self.assertEqual(art.console_media(adb, "/sdcard/ES-DE", "psx", "covers"), set())


class Systems(unittest.TestCase):
    def test_table_has_libretro_names(self):
        self.assertEqual(art.SYSTEMS["gc"]["libretro"], "Nintendo - GameCube")
        self.assertIn("gamecube", art.SYSTEMS["gc"]["folders"])
        self.assertTrue(art.SYSTEMS["cps"]["arcade"])


if __name__ == "__main__":
    unittest.main()
