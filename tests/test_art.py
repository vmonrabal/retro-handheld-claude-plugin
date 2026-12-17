import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401
import handheld
from fake_adb import FakeAdb
from handheld_lib import art, roms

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



def tree(*names, folder="Named_Boxarts"):
    return json.dumps({"truncated": False, "tree": [{"path": f"{folder}/{n}.png"} for n in names]}).encode()


class Getter:
    def __init__(self, replies):
        self.replies, self.urls = replies, []

    def __call__(self, url):
        self.urls.append(url)
        for key, reply in self.replies.items():
            if key in url:
                if isinstance(reply, Exception):
                    raise reply
                return reply
        raise OSError(f"404 {url}")


class LibretroNames(unittest.TestCase):
    def test_reads_the_repository_list_once(self):
        with tempfile.TemporaryDirectory() as cache:
            get = Getter({"Nintendo_-_Game_Boy/git/trees": tree("Tetris (World)", "Tetris (World) (Rev 1)")})
            first = art.libretro_names("gb", "covers", Path(cache), get)
            again = art.libretro_names("gb", "covers", Path(cache), get)
        self.assertEqual(first, ["Tetris (World)", "Tetris (World) (Rev 1)"])
        self.assertEqual(again, first)
        self.assertEqual(len(get.urls), 1)

    def test_only_the_media_asked_for(self):
        with tempfile.TemporaryDirectory() as cache:
            get = Getter({"git/trees": tree("A", folder="Named_Snaps")})
            self.assertEqual(art.libretro_names("gb", "covers", Path(cache), get), [])
            self.assertEqual(art.libretro_names("gb", "screenshots", Path(cache), get), ["A"])

    def test_a_list_that_cannot_be_read_is_none_and_not_cached(self):
        with tempfile.TemporaryDirectory() as cache:
            self.assertIsNone(art.libretro_names("gb", "covers", Path(cache), Getter({})))
            self.assertEqual(list(Path(cache).iterdir()), [])


class PickLibretro(unittest.TestCase):
    def test_same_name_is_exact(self):
        self.assertEqual(art.pick_libretro("Tetris (World)", ["Tetris (World)", "Tetris (World) (Rev 1)"]),
                         ("Tetris (World)", "exact"))

    def test_ampersand_name_is_exact(self):
        self.assertEqual(art.pick_libretro("Mario & Luigi (USA)", ["Mario _ Luigi (USA)"]), ("Mario _ Luigi (USA)", "exact"))

    def test_region_and_languages_in_common_win(self):
        names = ["Castlevania (USA)", "Castlevania (Europe) (En,Fr,De,Es,It)"]
        self.assertEqual(art.pick_libretro("Castlevania (Europe) (En,Fr,De,Es,It) (v1.03)", names),
                         ("Castlevania (Europe) (En,Fr,De,Es,It)", "probable"))

    def test_demos_and_betas_lose(self):
        names = ["Dr. Mario (World) (Beta)", "Dr. Mario (World) (Rev 1)", "Dr. Mario (Japan) (Demo) (Kiosk)"]
        self.assertEqual(art.pick_libretro("Dr. Mario (W) (V1.1)", names)[0], "Dr. Mario (World) (Rev 1)")

    def test_no_match(self):
        self.assertIsNone(art.pick_libretro("Earthbound", ["Tetris (World)"]))


class ArcadeNames(unittest.TestCase):
    def test_description_then_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            dat = Path(tmp) / "a.dat"
            dat.write_text("""<datafile>
<game name="progear"><description>Progear (USA 010117)</description></game>
<game name="progearu" cloneof="progear" romof="progear"><description>Progear (USA 010117) / clone?</description></game>
</datafile>""")
            games = roms.load_dat(dat)
        self.assertEqual(art.arcade_names("progearu", games), ["Progear (USA 010117) _ clone_", "Progear (USA 010117)"])
        self.assertEqual(art.arcade_names("unknown", games), [])



SMALL_FILES = "\n".join([
    f"{ROMS}/snes/Super Metroid (Europe).sfc",
    f"{ROMS}/snes/Earthbound (USA).sfc",
    f"{ROMS}/snes/Zelda (Europe).sfc",
    f"{ROMS}/gb/Tetris (W).gb",
]) + "\n"
COVERS = "/sdcard/ES-DE/downloaded_media/snes/covers"


def small_console():
    return FakeAdb({
        f"find {ROMS} -mindepth 2 -maxdepth 2 -type f": SMALL_FILES,
        f"find {ROMS} -mindepth 2 -maxdepth 2 -type d": "",
        f"find {COVERS} -maxdepth 1 -type f": f"{COVERS}/Zelda (Europe).jpg\n",
    })


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make(self.root, "pc/snes/images/Super Metroid (Europe)-thumb.png")
        self.get = Getter({"Nintendo_-_Game_Boy/git/trees": tree("Tetris (World)"), "git/trees": tree()})

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self):
        return art.make_plan(small_console(), ROMS, "/sdcard/ES-DE", [self.root / "pc"], ["covers"],
                             self.root / "cache", fetch=self.get)

    def test_sorts_every_game(self):
        plan = self.plan()
        self.assertEqual(plan["already"], {"snes": {"covers": 1}})
        by_name = {i["name"]: i for i in plan["items"]}
        self.assertEqual(set(by_name), {"Super Metroid (Europe)", "Earthbound (USA)", "Tetris (W)"})
        self.assertEqual(by_name["Super Metroid (Europe)"]["state"], "local")
        self.assertTrue(by_name["Super Metroid (Europe)"]["source"].endswith("-thumb.png"))
        self.assertEqual(by_name["Tetris (W)"]["state"], "libretro")
        self.assertEqual(by_name["Tetris (W)"]["how"], "probable")
        self.assertIn("Named_Boxarts/Tetris%20%28World%29.png", by_name["Tetris (W)"]["urls"][0])
        self.assertEqual(by_name["Earthbound (USA)"]["state"], "missing")

    def test_says_when_a_libretro_list_could_not_be_read(self):
        self.get = Getter({})
        plan = self.plan()
        self.assertTrue(any("gb" in w and "libretro" in w for w in plan["warnings"]), plan["warnings"])
        self.assertIn(plan["warnings"][0], "\n".join(art.summary(plan)))

    def test_arcade_bios_sets_are_not_games(self):
        dat = self.root / "fbneo.dat"
        dat.write_text("""<datafile>
<game name="neogeo" isbios="yes"><description>Neo Geo</description></game>
<game name="mslug" romof="neogeo"><description>Metal Slug</description></game>
</datafile>""")
        adb = FakeAdb({
            f"find {ROMS} -mindepth 2 -maxdepth 2 -type f": f"{ROMS}/neogeo/neogeo.zip\n{ROMS}/neogeo/mslug.zip\n",
            f"find {ROMS} -mindepth 2 -maxdepth 2 -type d": "",
        })
        plan = art.make_plan(adb, ROMS, "/sdcard/ES-DE", [self.root / "pc"], ["covers"], self.root / "cache",
                             roms.load_dat(dat), fetch=self.get)
        self.assertEqual([i["name"] for i in plan["items"]], ["mslug"])

    def test_command_line_summary_and_file(self):
        out_file = self.root / "plan.json"
        adb = small_console()
        adb.select = lambda: None
        text = io.StringIO()
        with mock.patch("handheld.make_adb", return_value=adb), mock.patch("handheld_lib.art.get", self.get), \
                redirect_stdout(text), redirect_stderr(text):
            code = handheld.main(["art", "plan", "--roms", ROMS, "--source", str(self.root / "pc"),
                                  "--cache", str(self.root / "cache"), "--out", str(out_file)])
        output = text.getvalue()
        self.assertEqual(code, 0, output)
        self.assertIn("snes: 1 already there, 1 from this computer, 0 from libretro, 1 not found", output)
        self.assertIn("gb: 0 already there, 0 from this computer, 1 from libretro, 0 not found", output)
        self.assertIn("Tetris (W) <- Tetris (World)", output)
        self.assertIn("Earthbound (USA)", output)
        self.assertEqual(len(json.loads(out_file.read_text())["items"]), 3)



IMAGE = b"\x89PNG\r\n\x1a\n" + b"x" * 40


def wanted(name="Tetris (W)", *libretro):
    libretro = libretro or ("Tetris (World)",)
    return {"system": "gb", "name": name, "media": "covers", "state": "libretro", "how": "probable",
            "libretro": libretro[0], "urls": [art.image_url("gb", "covers", n) for n in libretro]}


class Fetch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_saves_the_image_and_marks_it_local(self):
        plan = {"items": [wanted()]}
        problems = art.fetch_images(plan, self.cache, Getter({"Tetris%20%28World%29.png": IMAGE}))
        item = plan["items"][0]
        self.assertEqual(problems, [])
        self.assertEqual(item["state"], "local")
        self.assertEqual(Path(item["source"]).read_bytes(), IMAGE)
        self.assertEqual(list(self.cache.rglob("*.part")), [])

    def test_cached_image_is_not_downloaded_again(self):
        art.fetch_images({"items": [wanted()]}, self.cache, Getter({"Tetris": IMAGE}))
        get = Getter({})
        plan = {"items": [wanted()]}
        self.assertEqual(art.fetch_images(plan, self.cache, get), [])
        self.assertEqual(get.urls, [])
        self.assertEqual(plan["items"][0]["state"], "local")

    def test_follows_a_git_symlink_once(self):
        get = Getter({"Tetris%20%28World%29%20%28Rev%201%29.png": b"Tetris (World).png",
                      "Tetris%20%28World%29.png": IMAGE})
        plan = {"items": [wanted("Tetris (W)", "Tetris (World) (Rev 1)")]}
        self.assertEqual(art.fetch_images(plan, self.cache, get), [])
        self.assertEqual(Path(plan["items"][0]["source"]).read_bytes(), IMAGE)

    def test_tries_the_next_name(self):
        plan = {"items": [wanted("progearu", "Progear (clone)", "Progear")]}
        self.assertEqual(art.fetch_images(plan, self.cache, Getter({"/Progear.png": IMAGE})), [])
        self.assertEqual(plan["items"][0]["state"], "local")

    def test_not_an_image_is_a_problem(self):
        plan = {"items": [wanted()]}
        problems = art.fetch_images(plan, self.cache, Getter({"Tetris": b"<html>rate limited</html>" * 80}))
        self.assertEqual(len(problems), 1)
        self.assertIn("Tetris (W)", problems[0])
        self.assertEqual(plan["items"][0]["state"], "libretro")
        self.assertEqual(list(self.cache.rglob("*.png")), [])

    def test_local_items_are_left_alone(self):
        item = {"system": "gb", "name": "X", "media": "covers", "state": "local", "how": "exact", "source": "/x.png"}
        get = Getter({})
        self.assertEqual(art.fetch_images({"items": [item]}, self.cache, get), [])
        self.assertEqual(get.urls, [])



MEDIA_ROOT = "/sdcard/ES-DE/downloaded_media"
PSX = f"{MEDIA_ROOT}/psx/covers"


class Push(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make(self.root, "pc/a.png", "pc/b.jpg", "pc/c.png")
        self.items = [
            {"system": "psx", "name": "Alundra (Europe)", "media": "covers", "state": "local", "source": str(self.root / "pc/a.png")},
            {"system": "psx", "name": "Grandia.m3u", "media": "covers", "state": "local", "source": str(self.root / "pc/b.jpg")},
            {"system": "psx", "name": "Already", "media": "covers", "state": "local", "source": str(self.root / "pc/c.png")},
            {"system": "psx", "name": "Nothing", "media": "covers", "state": "missing"},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def push(self, after):
        adb = FakeAdb({f"find {PSX} -maxdepth 1 -type f": [f"{PSX}/Already.png\n", after]})
        staging = self.root / "staging"
        staging.mkdir()
        done = art.push_images(adb, {"items": self.items}, "/sdcard/ES-DE", staging)
        return adb, staging, done

    def test_stops_es_de_and_copies_only_what_is_missing(self):
        after = f"{PSX}/Already.png\n{PSX}/Alundra (Europe).png\n{PSX}/Grandia.m3u.jpg\n"
        adb, staging, (count, problems) = self.push(after)
        self.assertEqual(adb.calls[0], "am force-stop org.es_de.frontend")
        self.assertEqual(sorted(p.name for p in (staging / "psx" / "covers").iterdir()),
                         ["Alundra (Europe).png", "Grandia.m3u.jpg"])
        self.assertEqual([c for c in adb.calls if c == MEDIA_ROOT], [MEDIA_ROOT])
        self.assertEqual((count, problems), (2, []))

    def test_reports_images_that_did_not_arrive(self):
        _, _, (count, problems) = self.push(f"{PSX}/Already.png\n{PSX}/Alundra (Europe).png\n")
        self.assertEqual(count, 1)
        self.assertIn("Grandia.m3u", problems[0])

    def test_nothing_to_copy(self):
        for item in self.items:
            item["state"] = "missing"
        adb, _, done = self.push("")
        self.assertEqual(done, (0, []))
        self.assertNotIn(MEDIA_ROOT, adb.calls)


class AdbPush(unittest.TestCase):
    def test_windows_adb_from_wsl_gets_a_windows_path(self):
        from handheld_lib import adb as A
        seen = []
        tool = A.Adb("C:/tools/adb.exe", run=lambda command, **_: seen.append(command) or
                     __import__("subprocess").CompletedProcess([], 0, b"1 file pushed", b""))
        with mock.patch.object(A, "is_wsl", return_value=True), \
                mock.patch.object(A, "windows_path", return_value="\\\\wsl\\x\\staging"):
            tool.push(Path("/home/x/staging"), "/sdcard/ES-DE/downloaded_media")
        self.assertEqual(seen[0][-3:], ["push", "\\\\wsl\\x\\staging\\.", "/sdcard/ES-DE/downloaded_media"])


if __name__ == "__main__":
    unittest.main()
