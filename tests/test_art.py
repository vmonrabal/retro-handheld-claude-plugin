import tempfile
import unittest
from pathlib import Path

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



def make(root: Path, *paths: str) -> None:
    for p in paths:
        (root / p).parent.mkdir(parents=True, exist_ok=True)
        (root / p).write_bytes(b"\x89PNG")


class LocalImages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make(self.root,
             "retrobat/roms/snes/images/Super Metroid (Europe)-thumb.jpg",
             "retrobat/roms/snes/images/Super Metroid (Europe)-image.png",
             "retrobat/roms/gamecube/images/Luigi's Mansion-thumb.png",
             "retrobat/roms/cps2/images/progear-thumb.png",
             "esde/downloaded_media/psx/covers/Alundra (Europe).png",
             "esde/downloaded_media/psx/screenshots/Alundra (Europe).png",
             "ra/thumbnails/Nintendo - Nintendo DS/Named_Boxarts/Mario _ Luigi - Bowser's Inside Story (Europe).png")
        self.index = art.index_sources([self.root], "covers")

    def tearDown(self):
        self.tmp.cleanup()

    def find(self, system, name, parent=None):
        hit = art.find_local(system, name, self.index, parent)
        return (hit[0].name, hit[1]) if hit else None

    def test_retrobat_thumb_is_the_cover(self):
        self.assertEqual(self.find("snes", "Super Metroid (Europe)"), ("Super Metroid (Europe)-thumb.jpg", "exact"))

    def test_esde_covers_folder(self):
        self.assertEqual(self.find("psx", "Alundra (Europe)"), ("Alundra (Europe).png", "exact"))

    def test_screenshots_index_only_has_screenshots(self):
        shots = art.index_sources([self.root], "screenshots")
        self.assertEqual(art.find_local("psx", "Alundra (Europe)", shots)[0].parent.name, "screenshots")
        self.assertIsNone(art.find_local("snes", "Super Metroid (Europe)", shots))

    def test_other_folder_names_for_the_system(self):
        self.assertEqual(self.find("gc", "Luigi's Mansion"), ("Luigi's Mansion-thumb.png", "exact"))

    def test_arcade_systems_search_each_other(self):
        self.assertEqual(self.find("cps", "progear"), ("progear-thumb.png", "exact"))

    def test_clone_uses_the_parent(self):
        self.assertEqual(self.find("cps", "progearu", parent="progear"), ("progear-thumb.png", "exact"))

    def test_title_without_tags_is_probable(self):
        self.assertEqual(self.find("snes", "Super Metroid (USA, Europe) [!]"), ("Super Metroid (Europe)-thumb.jpg", "probable"))

    def test_libretro_layout_and_ampersand(self):
        self.assertEqual(self.find("nds", "Mario & Luigi - Bowser's Inside Story"),
                         ("Mario _ Luigi - Bowser's Inside Story (Europe).png", "probable"))

    def test_folder_game_matches_without_m3u(self):
        self.assertEqual(self.find("psx", "Alundra.m3u"), ("Alundra (Europe).png", "probable"))

    def test_nothing_found(self):
        self.assertIsNone(self.find("snes", "Earthbound"))


class Loose(unittest.TestCase):
    def test_ampersand_underscore_and_word_and_are_the_same(self):
        self.assertEqual(art.loose("Mario & Luigi"), art.loose("Mario _ Luigi"))
        self.assertEqual(art.loose("Mario & Luigi"), art.loose("Mario and Luigi"))

    def test_tags_and_discs_are_ignored(self):
        self.assertEqual(art.loose("Grandia (Spain) (Disc 1) [!]"), "grandia")


if __name__ == "__main__":
    unittest.main()
