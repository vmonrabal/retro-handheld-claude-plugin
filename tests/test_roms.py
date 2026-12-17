import io
import json
import tempfile
import unittest
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
from pathlib import Path

import support  # noqa: F401
import handheld
from handheld_lib import roms
from handheld_lib.adb import HandheldError


def data(tag: str, size: int = 16) -> bytes:
    return (tag.encode() * size)[:size]


def crc(blob: bytes) -> str:
    return "%08x" % zlib.crc32(blob)


# Pieces of the made-up arcade boards used below.
BIOS = data("bios")
PARENT_A, PARENT_B = data("pa"), data("pb")
CLONE_A = data("ca")
SOLO_A, SOLO_B = data("sa"), data("sb")
NEO_A = data("na")

DAT = f"""<?xml version="1.0"?>
<datafile>
  <game name="neobios" isbios="yes"><rom name="bios.rom" size="16" crc="{crc(BIOS)}"/></game>
  <game name="parent"><rom name="a.rom" size="16" crc="{crc(PARENT_A)}"/><rom name="b.rom" size="16" crc="{crc(PARENT_B)}"/></game>
  <game name="clone" cloneof="parent" romof="parent">
    <rom name="a.rom" size="16" crc="{crc(PARENT_A)}"/><rom name="c.rom" size="16" crc="{crc(CLONE_A)}"/>
  </game>
  <game name="solo"><rom name="s1.rom" size="16" crc="{crc(SOLO_A)}"/><rom name="s2.rom" size="16" crc="{crc(SOLO_B)}"/>
    <rom name="missing.rom" size="16" status="nodump"/></game>
  <game name="neogame" romof="neobios"><rom name="bios.rom" size="16" crc="{crc(BIOS)}"/><rom name="n.rom" size="16" crc="{crc(NEO_A)}"/></game>
</datafile>
"""


def make_zip(path: Path, members: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for name, blob in members.items():
            z.writestr(name, blob)
    return path


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dat = self.root / "test.dat"
        self.dat.write_text(DAT, encoding="utf-8")
        self.games = self.root / "games"
        self.games.mkdir()


class LoadDat(Folder):
    def test_reads_games_parents_and_bios(self):
        dat = roms.load_dat(self.dat)
        self.assertEqual(dat["clone"].parent, "parent")
        self.assertEqual(dat["neogame"].bios, "neobios")
        self.assertTrue(dat["neobios"].is_bios)
        self.assertEqual({r.name for r in dat["solo"].roms}, {"s1.rom", "s2.rom"})  # nodump left out

    def test_not_a_dat(self):
        bad = self.root / "bad.dat"
        bad.write_text("hello", encoding="utf-8")
        with self.assertRaises(HandheldError):
            roms.load_dat(bad)


class Audit(Folder):
    def audit(self, *names):
        dat = roms.load_dat(self.dat)
        return {r.name: r for r in roms.audit_folder(self.games, dat, sources=[])}

    def test_complete_set(self):
        make_zip(self.games / "parent.zip", {"a.rom": PARENT_A, "b.rom": PARENT_B})
        self.assertEqual(self.audit()["parent"].status, "complete")

    def test_files_are_matched_by_checksum_not_by_name(self):
        make_zip(self.games / "parent.zip", {"x": PARENT_A, "y": PARENT_B})
        self.assertEqual(self.audit()["parent"].status, "complete")

    def test_clone_without_its_parent(self):
        make_zip(self.games / "clone.zip", {"c.rom": CLONE_A})
        result = self.audit()["clone"]
        self.assertEqual(result.status, "needs parent")
        self.assertEqual(result.needs, "parent")

    def test_clone_with_its_parent_in_the_folder(self):
        make_zip(self.games / "clone.zip", {"c.rom": CLONE_A})
        make_zip(self.games / "parent.zip", {"a.rom": PARENT_A, "b.rom": PARENT_B})
        self.assertEqual(self.audit()["clone"].status, "complete")

    def test_game_without_its_bios(self):
        make_zip(self.games / "neogame.zip", {"n.rom": NEO_A})
        result = self.audit()["neogame"]
        self.assertEqual(result.status, "needs bios")
        self.assertEqual(result.needs, "neobios")
        self.assertFalse(result.repairable)  # rebuilding the zip does not bring the BIOS

    def test_missing_files(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A})
        result = self.audit()["solo"]
        self.assertEqual(result.status, "missing 1")
        self.assertEqual(result.missing, ["s2.rom"])

    def test_damaged_zip(self):
        (self.games / "solo.zip").write_bytes(b"not a zip")
        self.assertEqual(self.audit()["solo"].status, "damaged")

    def test_unknown_set(self):
        make_zip(self.games / "other.zip", {"z": data("zz")})
        self.assertEqual(self.audit()["other"].status, "unknown")

    def test_only_some_names(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A, "s2.rom": SOLO_B})
        make_zip(self.games / "parent.zip", {"a.rom": PARENT_A, "b.rom": PARENT_B})
        dat = roms.load_dat(self.dat)
        self.assertEqual([r.name for r in roms.audit_folder(self.games, dat, [], names={"solo"})], ["solo"])

    def test_repairable_from_another_source(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A})
        other = make_zip(self.root / "other" / "something.zip", {"whatever": SOLO_B})
        dat = roms.load_dat(self.dat)
        result = {r.name: r for r in roms.audit_folder(self.games, dat, sources=[other.parent])}["solo"]
        self.assertEqual(result.status, "missing 1")
        self.assertTrue(result.repairable)

    def test_set_found_only_in_a_source(self):
        make_zip(self.root / "other" / "solo.zip", {"s1.rom": SOLO_A, "s2.rom": SOLO_B})
        dat = roms.load_dat(self.dat)
        found = roms.audit_folder(self.games, dat, sources=[self.root / "other"], names={"solo"})
        self.assertEqual((found[0].status, found[0].repairable), ("not in folder", True))


class Repair(Folder):
    def test_rebuilds_a_non_merged_set_in_a_new_folder(self):
        original = make_zip(self.games / "clone.zip", {"c.rom": CLONE_A})
        before = original.read_bytes()
        make_zip(self.root / "other" / "p.zip", {"x": PARENT_A})
        dat = roms.load_dat(self.dat)
        out = self.root / "fixed"
        written = roms.repair(self.games, dat, [self.root / "other"], out, names={"clone"})
        self.assertEqual(written, [out / "clone.zip"])
        with zipfile.ZipFile(out / "clone.zip") as z:
            self.assertEqual(sorted(z.namelist()), ["a.rom", "c.rom"])
            self.assertEqual(z.read("a.rom"), PARENT_A)
        self.assertEqual(original.read_bytes(), before)

    def test_bios_files_stay_out(self):
        make_zip(self.games / "neogame.zip", {"n.rom": NEO_A, "bios.rom": BIOS})
        dat = roms.load_dat(self.dat)
        roms.repair(self.games, dat, [], self.root / "fixed", names={"neogame"})
        with zipfile.ZipFile(self.root / "fixed" / "neogame.zip") as z:
            self.assertEqual(z.namelist(), ["n.rom"])

    def test_skips_what_cannot_be_completed(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A})
        dat = roms.load_dat(self.dat)
        self.assertEqual(roms.repair(self.games, dat, [], self.root / "fixed", names={"solo"}), [])

    def test_refuses_to_write_inside_a_source(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A, "s2.rom": SOLO_B})
        dat = roms.load_dat(self.dat)
        for out in (self.games, self.games / "sub"):
            with self.subTest(out=out), self.assertRaises(HandheldError):
                roms.repair(self.games, dat, [], out)

    def test_never_overwrites(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A, "s2.rom": SOLO_B})
        out = self.root / "fixed"
        make_zip(out / "solo.zip", {"keep": b"me"})
        dat = roms.load_dat(self.dat)
        self.assertEqual(roms.repair(self.games, dat, [], out), [])
        with zipfile.ZipFile(out / "solo.zip") as z:
            self.assertEqual(z.namelist(), ["keep"])


class Discs(Folder):
    def test_cue_with_missing_track(self):
        (self.games / "a.cue").write_text('FILE "a (Track 1).bin" BINARY\nFILE "a (Track 2).bin" BINARY\n')
        (self.games / "a (Track 1).bin").write_bytes(b"x")
        problems = dict(roms.check_discs(self.games))
        self.assertIn("a (Track 2).bin", problems["a.cue"])

    def test_gdi_and_m3u(self):
        (self.games / "g.gdi").write_text("2\n1 0 4 2352 track01.bin 0\n2 600 0 2352 \"track 02.raw\" 0\n")
        (self.games / "track01.bin").write_bytes(b"x")
        (self.games / "set.m3u").write_text("disc1.chd\n\ndisc2.chd\n")
        (self.games / "disc1.chd").write_bytes(b"MComprHD" + b"\0" * 8)
        problems = dict(roms.check_discs(self.games))
        self.assertIn("track 02.raw", problems["g.gdi"])
        self.assertIn("disc2.chd", problems["set.m3u"])

    def test_m3u_that_lists_files_that_are_not_discs(self):
        (self.games / "g.m3u").write_text("g.chd\ng.sbi\n")
        (self.games / "g.chd").write_bytes(b"MComprHD" + b"\0" * 8)
        (self.games / "g.sbi").write_bytes(b"SBI")
        problems = dict(roms.check_discs(self.games))
        self.assertIn("g.sbi", problems["g.m3u"])
        self.assertIn("not a disc", problems["g.m3u"])

    def test_good_files_give_no_problems(self):
        (self.games / "ok.cue").write_text('FILE "ok.bin" BINARY\n')
        (self.games / "ok.bin").write_bytes(b"x")
        (self.games / "ok.chd").write_bytes(b"MComprHD" + b"\0" * 8)
        self.assertEqual(roms.check_discs(self.games, deep=True), [])

    def test_deep_finds_a_chd_without_its_signature(self):
        (self.games / "bad.chd").write_bytes(b"garbage")
        self.assertEqual(roms.check_discs(self.games), [])
        self.assertEqual([p for p, _ in roms.check_discs(self.games, deep=True)], ["bad.chd"])

    def test_only_the_named_files_and_what_they_point_to(self):
        (self.games / "sub").mkdir()
        (self.games / "sub" / "pick.m3u").write_text("d1.chd\n")
        (self.games / "sub" / "d1.chd").write_bytes(b"garbage")
        (self.games / "other.chd").write_bytes(b"garbage")
        (self.games / "x.zip").write_bytes(b"PK broken")
        found = roms.check_discs(self.games, deep=True, names={"pick.m3u"})
        self.assertEqual([p for p, _ in found], ["sub/d1.chd"])

    def test_named_files_that_are_not_there(self):
        found = dict(roms.check_discs(self.games, names={"lost.iso"}))
        self.assertIn("not found", found["lost.iso"])

    def test_damaged_zip_in_any_folder(self):
        (self.games / "x.zip").write_bytes(b"PK broken")
        self.assertEqual([p for p, _ in roms.check_discs(self.games)], ["x.zip"])


class Command(Folder):
    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = handheld.main(list(argv))
        return code, out.getvalue()

    def test_arcade_report(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A})
        make_zip(self.games / "parent.zip", {"a.rom": PARENT_A, "b.rom": PARENT_B})
        code, text = self.run_cli("check", "arcade", str(self.games), "--dat", str(self.dat))
        self.assertEqual(code, 0)
        self.assertIn("parent", text)
        self.assertIn("missing 1", text)
        self.assertIn("1 complete", text)

    def test_arcade_json(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A, "s2.rom": SOLO_B})
        _, text = self.run_cli("check", "arcade", str(self.games), "--dat", str(self.dat), "--json")
        self.assertEqual(json.loads(text)[0]["status"], "complete")

    def test_names_from_a_file(self):
        make_zip(self.games / "solo.zip", {"s1.rom": SOLO_A, "s2.rom": SOLO_B})
        make_zip(self.games / "parent.zip", {"a.rom": PARENT_A, "b.rom": PARENT_B})
        listing = self.root / "names.txt"
        listing.write_text("solo.zip\n", encoding="utf-8")
        _, text = self.run_cli("check", "arcade", str(self.games), "--dat", str(self.dat), "--names", str(listing), "--json")
        self.assertEqual([r["name"] for r in json.loads(text)], ["solo"])

    def download(self, body):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        with mock.patch("urllib.request.urlopen", return_value=response):
            return self.run_cli("check", "dat", "fbneo", "--to", str(self.root / "dats"))

    def test_dat_download_is_kept_when_it_reads(self):
        code, text = self.download(DAT.encode())
        self.assertEqual(code, 0)
        self.assertIn("5 sets", text)
        self.assertTrue((self.root / "dats" / "fbneo.dat").is_file())

    def test_a_cut_dat_is_not_kept(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code, _ = self.download(DAT.encode()[:400])
        self.assertEqual(code, 1)
        self.assertIn("broken", err.getvalue())
        self.assertEqual(list((self.root / "dats").glob("*")), [])

    def test_discs_with_names(self):
        (self.games / "ok.cue").write_text('FILE "ok.bin" BINARY\n')
        (self.games / "ok.bin").write_bytes(b"x")
        listing = self.root / "names.txt"
        listing.write_text("ok.cue\nlost.chd\n", encoding="utf-8")
        _, text = self.run_cli("check", "discs", str(self.games), "--names", str(listing), "--deep")
        self.assertIn("lost.chd: not found", text)
        self.assertIn("1 problems found", text)

    def test_dat_names_the_official_sources(self):
        self.assertEqual(set(roms.DATS), {"fbneo", "mame2003-plus"})
        for url in roms.DATS.values():
            self.assertRegex(url, r"^https://raw\.githubusercontent\.com/libretro/")


if __name__ == "__main__":
    unittest.main()
