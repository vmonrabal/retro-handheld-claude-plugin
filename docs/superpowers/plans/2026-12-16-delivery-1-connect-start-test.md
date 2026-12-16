# Delivery 1 (connect, start, test) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An installable Claude Code plugin that connects to an Android handheld, identifies it, plans the setup, and tests games with real evidence.

**Architecture:** Skills are short Markdown files. They call one Python command-line tool, `handheld.py`, which talks to ADB. Facts live in JSON (`data/`, `devices/`) and prose (`reference/`), so later skills can be added or split without moving them.

**Tech Stack:** Python 3.9+ standard library, `unittest`, ADB, Claude Code plugin format, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-16-retro-handheld-config-design.md`

**Out of this plan:** the other six skills, the Android folder picker, file copies, settings backups, the website section and publishing. Each later delivery gets its own plan.

## Global Constraints

- Plugin and marketplace name: `retro-handheld-config`. Repository: `vmonrabal/retro-handheld-claude-plugin`.
- Everything in the repository is in English. Skills tell Claude to reply in the person's language.
- Python standard library only. Must run on Windows, macOS, Linux, and WSL calling a Windows `adb.exe`.
- Never search for, link to or download games, BIOS, firmware or keys.
- No personal data in the repository or in output: no serial numbers, SD card ids, personal paths or email addresses.
- `look` commands never change the console, apart from one temporary file in `/data/local/tmp`. `do` commands may. Skills pre-approve only `look`.
- Controls are pressed by text or id. No fixed coordinates in code, data or skills.
- The AYN Thor must not be reset, and nothing on it is deleted.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Nothing is pushed.

## Review Focus

1. **Game names with quotes, spaces, brackets, accents or `$`** (`'88 Games`, `Virtua Striker 4 Ver.2006 [x]`): the right game launches and no part of the name runs as a command. Task 4.
2. **Console visible but not usable** (`unauthorized`, `offline`, or two devices): the tool says what to do next and does not pick one. Task 1.
3. **The same text appears twice, or on both screens:** the tool lists the matches and presses nothing until told which. Task 3.
4. **An app that dies, or hands over to another app, after launch:** reported as not running, even if `am start` succeeded. Task 4.
5. **USB drops in the middle of a command:** a clear message within the timeout, not a hang or a traceback. Task 1.

## Files

```
.claude-plugin/marketplace.json
.github/workflows/test.yml
LICENSE  README.md  .gitignore
plugins/retro-handheld-config/
  .claude-plugin/plugin.json
  skills/{connect,start,test}/SKILL.md
  scripts/handheld.py            argument parsing and printing only
  scripts/handheld_lib/adb.py    find and run adb
  scripts/handheld_lib/device.py identify the console, match a profile
  scripts/handheld_lib/screen.py displays, controls, captures, input
  scripts/handheld_lib/launch.py build launch commands, gather evidence
  scripts/handheld_lib/progress.py  create the progress folder
  data/launchers.json            how each emulator is opened
  data/systems.json              emulator and core per system
  devices/ayn-thor.json  devices/ayn-thor.md
  reference/safety.md  reference/evidence.md  reference/failures.md
tests/  fake_adb.py  test_*.py  fixtures/
```

All tests run with `python3 -m unittest discover -s tests -v` from the root.

---

### Task 1: Plugin skeleton and a reliable ADB connection

**Files:** Create `.claude-plugin/marketplace.json`, `plugin.json`, `.gitignore`, `LICENSE` (MIT, holder `vmonrabal`), `handheld.py`, `handheld_lib/__init__.py`, `adb.py`, `tests/fake_adb.py`, `tests/test_adb.py`.

**Interfaces (produces):**
- `class HandheldError(Exception)`: its message is shown to the person, without a traceback, exit code 1.
- `find_adb(env: Mapping[str, str] = os.environ) -> str`
- `class Adb(path: str, serial: str | None = None)` with
  `devices() -> list[Device]`, `select() -> Device`,
  `shell(*args: str, timeout: float = 30) -> str`,
  `exec_out(*args: str, timeout: float = 30) -> bytes`
- `@dataclass Device(serial: str, state: str, model: str)`
- CLI: `handheld.py look devices`

`tests/fake_adb.py` exposes `FakeAdb(replies: dict[str, str | bytes])`, with the same methods as `Adb` and a `calls: list[str]` record. Later tasks use it.

- [ ] **Step 1: Write the failing tests**

```python
def test_env_override_wins(self):
    self.assertEqual(find_adb({"HANDHELD_ADB": self.real_file, "PATH": ""}), self.real_file)
def test_missing_adb_explains_how_to_get_it(self):
    with self.assertRaisesRegex(HandheldError, "platform-tools"): find_adb({"PATH": ""})
def test_parses_states(self):
    out = "List of devices attached\r\nA1\tdevice product:x model:AYN_Thor\r\nB2\tunauthorized usb:1\r\n"
    self.assertEqual([(d.serial, d.state, d.model) for d in parse_devices(out)],
                     [("A1", "device", "AYN_Thor"), ("B2", "unauthorized", "")])
def test_select_unauthorized(self):   # message mentions accepting the prompt on the console
def test_select_offline(self):        # message mentions unplugging and plugging in again
def test_select_none(self):           # message mentions USB debugging and a data cable
def test_select_two_devices(self):    # raises, names both models, mentions --serial
def test_shell_quotes_every_argument(self):
    # shell("ls", "/a b/'88 $(id)") sends exactly: ls '/a b/'"'"'88 $(id)'
def test_shell_strips_carriage_returns(self):
def test_timeout_becomes_handheld_error(self):  # subprocess.TimeoutExpired -> "stopped answering"
def test_lost_device_becomes_handheld_error(self):  # stderr "device 'A1' not found"
```

- [ ] **Step 2: Run them.** Expected: FAIL, `No module named 'handheld_lib'`.
- [ ] **Step 3: Implement.** Search order: `HANDHELD_ADB`, `PATH` (`adb`, `adb.exe`), then `~/Library/Android/sdk`, `~/Android/Sdk`, `%LOCALAPPDATA%\Android\Sdk`, each with `platform-tools/`, and under WSL `/mnt/c/Users/*/AppData/Local/Android/Sdk/platform-tools/adb.exe`. Run with `stdin=DEVNULL`; when the path ends in `.exe` under WSL, use its own folder as working directory. `shell` joins arguments with `shlex.quote`. `look devices` prints model and state, and serials only when there are two or more devices.
- [ ] **Step 4: Run the tests.** Expected: PASS. Then `claude plugin validate .` Expected: `Validation passed`, with or without warnings (there are no skills yet).
- [ ] **Step 5: Commit** "Add plugin skeleton and ADB connection".

### Task 2: Identify the console

**Files:** Create `device.py`, `devices/ayn-thor.json`, `devices/ayn-thor.md`, `tests/test_device.py`. Modify `handheld.py`.

**Interfaces:**
- Consumes: `Adb.shell`.
- Produces: `read_info(adb) -> dict` with keys `manufacturer, model, android, sdk, soc, ram_gb, displays, volumes, packages`; `load_profiles(folder: Path) -> list[dict]`; `match_profile(info: dict, profiles: list[dict]) -> dict | None`. CLI: `look info [--json]`.

Profile keys: `id, name, status ("tested" | "experimental"), match {manufacturer, model}, displays [{role: "main" | "second", logical}], notes_file`.

Facts for the Thor, recorded while setting it up: logical display 0 is the top screen and 4 the bottom one. Physical capture ids differ per unit, so they are read, never stored. `ayn-thor.md` covers: two screens; 8 GB of RAM on the Base model and the Switch games that ran out of it; built-in controls appear as an Xbox controller; Dolphin and Cemu arrived without button mapping; Flycast needs access to each system folder separately. Say that performance notes come from short tests.

- [ ] **Step 1: Write the failing tests**

```python
def test_reads_props_and_memory(self):       # MemTotal: 7654321 kB -> ram_gb == 8 (rounded up to the marketed size)
def test_lists_removable_volume_separately(self):  # /storage listing with emulated, self, 1234-ABCD -> ["1234-ABCD"]
def test_matches_thor_case_insensitively(self):
def test_unknown_console_returns_none(self):  # manufacturer "AYANEO" -> None
def test_every_profile_has_required_keys(self):
def test_no_profile_contains_a_serial_or_card_id(self):  # regex [0-9A-F]{4}-[0-9A-F]{4} finds nothing
def test_info_output_hides_serial(self):
def test_info_says_unknown_console_is_untested(self):
def test_linux_handheld_is_refused(self):  # no ro.build.version.sdk -> HandheldError mentioning Android
```

- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** with `getprop`, `/proc/meminfo`, `ls /storage`, `pm list packages -3`, and `screen.list_displays` once Task 3 exists (until then `displays` is `[]`). `match.model` stays `"Thor"` with substring matching until Task 8 reads the real strings.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** "Identify the console and add the AYN Thor profile".

### Task 3: See and press the screen

**Files:** Create `screen.py`, `tests/test_screen.py`, `tests/fixtures/{two_screens.xml,displays.txt}` (written by hand, with invented app texts). Modify `device.py`, `handheld.py`.

**Interfaces:**
- Consumes: `Adb.shell`, `Adb.exec_out`.
- Produces: `@dataclass Control(text, desc, id, display, bounds, checked)` with `center -> tuple[int, int]`; `@dataclass Display(logical: int, physical: str, role: str)`; `list_displays(adb) -> list[Display]`; `read_controls(adb) -> list[Control]`; `find(controls, query, display=None) -> list[Control]`; `press(adb, query, display=None, index=None) -> Control`; `capture(adb, display: Display, out: Path) -> Path`.
- CLI: `look screen [--out DIR]` (captures every display, prints controls), `do press TEXT [--display N] [--index N]`, `do key {back,home,enter,up,down,left,right,a,b,x,y,start,select}`, `do scroll {up,down} [--display N]`, `do wake`.

- [ ] **Step 1: Write the failing tests**

```python
def test_parses_both_windows(self):          # controls with display 0 and 4
def test_unescapes_text(self):               # "Dungeons &amp; Dragons" -> "Dungeons & Dragons"
def test_exact_match_beats_partial(self):    # "Save" chosen over "Save state"
def test_matches_description_and_id(self):
def test_ambiguous_press_lists_and_does_nothing(self):
    with self.assertRaisesRegex(HandheldError, "2 matches"): press(self.adb, "Settings")
    self.assertFalse([c for c in self.adb.calls if "input" in c])
def test_index_resolves_ambiguity(self):     # sends: input -d 4 tap X Y, at the centre
def test_missing_text_reports_what_is_visible(self):
def test_empty_dump_retries_then_explains(self):  # 4 tries; games draw no controls, suggests a capture
def test_capture_uses_physical_id(self):     # screencap -d <physical> -p
def test_capture_rejects_non_png(self):      # nothing written
def test_single_screen_console(self):
```

- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Dump with `uiautomator dump --windows /data/local/tmp/handheld-ui.xml`, then `cat`. Read physical ids from `dumpsys SurfaceFlinger --display-id` and logical ones from `dumpsys display` (`mDisplayId=`), pairing them by the `uniqueId "local:<physical>"` entries. Scroll distance is a fraction of the display size.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** "Read, capture and press the screen on one or two displays".

### Task 4: Launch a game and gather evidence

**Files:** Create `launch.py`, `data/launchers.json`, `data/systems.json`, `tests/test_launch.py`. Modify `handheld.py`.

**Interfaces:**
- Consumes: `Adb`, `screen.capture`, `screen.list_displays`.
- Produces: `saf_uri(path: str, roms: str, system: str) -> str`; `build_command(emulator: str, path: str, roms: str, system: str, core: str | None, package: str) -> list[str]`; `@dataclass Evidence(running: bool, foreground: str, crashes: list[str], captures: list[Path])`; `launch(adb, system, path, roms, emulator=None, core=None, wait=None, out=...) -> Evidence`.
- CLI: `look games SYSTEM --roms PATH [--match TEXT]`, `do launch SYSTEM PATH --roms PATH [--emulator] [--core] [--wait]`, `do stop PACKAGE`.

`launchers.json`, taken from ES-DE's official Android configuration. `S` is the content URI, `P` the plain path:

| Key | Components, in order of preference | Arguments |
|---|---|---|
| `retroarch` | `com.retroarch.aarch64/`, `com.retroarch.ra32/`, `com.retroarch/` + `com.retroarch.browser.retroactivity.RetroActivityFuture` | `--es ROM P --es LIBRETRO /data/data/<package>/cores/<core>_libretro_android.so --es CONFIGFILE /storage/emulated/0/Android/data/<package>/files/retroarch.cfg` |
| `duckstation` | `com.github.stenzek.duckstation/.EmulationActivity` | `--ez resumeState false --es bootPath S`, clear flags |
| `nethersx2` | `xyz.aethersx2.android/.EmulationActivity` | `-a android.intent.action.MAIN --es bootPath S`, clear flags |
| `ppsspp` | `org.ppsspp.ppssppgold/org.ppsspp.ppsspp.PpssppActivity`, `org.ppsspp.ppsspp/.PpssppActivity` | `-a android.intent.action.VIEW -c android.intent.category.DEFAULT -d S` |
| `watermelonds` | `me.magnum.melondualds/me.magnum.melonds.ui.emulator.EmulatorActivity` | `-a me.magnum.melonds.LAUNCH_ROM --es uri S` |
| `azahar` | `org.azahar_emu.azahar/org.citra.citra_emu.activities.EmulationActivity` | `-d S`, clear flags |
| `dolphin` | `org.dolphinemu.dolphinemu/.ui.main.TvMainActivity` | `-a android.intent.action.MAIN -c android.intent.category.LEANBACK_LAUNCHER --es AutoStartFile S` |
| `cemu` | `info.cemu.cemu/.emulation.EmulationActivity` | `-d S` |
| `eden` | `dev.eden.eden_emulator/org.yuzu.yuzu_emu.activities.EmulationActivity` | `-a android.nfc.action.TECH_DISCOVERED -d S` |
| `flycast` | `com.flycast.emulator/.MainActivity` | `-a android.intent.action.VIEW -d S` |
| `vita3k` | `org.vita3k.emulator/.Emulator` | `--esa AppStartParameters -r,<name without extension>` |

Clear flags: `--activity-clear-task --activity-clear-top`. Use the first component whose package is installed.

`systems.json` has one entry per system in the website's `src/data/sistemas.ts`: `{emulator, core, wait, slow_note}`. `core` is the library name from ES-DE's `es_systems.xml` for the label used on the website (for example `Snes9x - Current` is `snes9x`, `MAME - Current` is `mamearcade`, `Supermodel` is `supermodel`). `wait` is 15 seconds, except 45 for `mame` and `cps`, 70 for `naomi` and `naomi2`, and 40 for `switch` and `wiiu`.

- [ ] **Step 1: Write the failing tests**

```python
def test_saf_uri_on_card(self):
    self.assertEqual(saf_uri("/storage/1234-ABCD/Roms/naomi2/a b.zip", "/storage/1234-ABCD/Roms", "naomi2"),
      "content://com.android.externalstorage.documents/tree/1234-ABCD%3ARoms%2Fnaomi2/document/1234-ABCD%3ARoms%2Fnaomi2%2Fa%20b.zip")
def test_saf_uri_on_internal_storage(self):  # /storage/emulated/0 and /sdcard -> volume "primary"
def test_retroarch_command(self):            # exact argument list for snes + snes9x
def test_hostile_names_stay_one_argument(self):
    # "'88 Games.zip", "a$(reboot).zip", "Pokémon [x] & y.zip" survive shlex round trip unchanged
def test_every_launcher_builds(self):        # one sub-test per key
def test_every_system_names_a_known_launcher(self):
def test_retroarch_systems_have_a_core(self):
def test_missing_emulator_is_named(self):    # HandheldError names the app; nothing launched
def test_game_outside_roms_is_refused(self): # includes "../"
def test_app_that_died_is_not_running(self): # pidof empty -> running False, crash lines included
def test_other_app_in_front_is_reported(self):
def test_output_never_says_works(self):      # "running" is printed with "look at the capture"
```

- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Order: wake the screen, `am force-stop <package>`, note the console clock, `am start`, wait, `pidof`, `topResumedActivity` from `dumpsys activity activities`, `logcat -b crash -d -T <clock>`, capture every display. Never clear the log. `do launch` refuses to start while another known emulator is in front unless given `--replace`, so a running game is not lost.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** "Launch games the way ES-DE does and gather evidence".

### Task 5: Progress that survives between sessions

**Files:** Create `progress.py`, `tests/test_progress.py`. Modify `handheld.py`.

**Interfaces:** Produces `init(folder: Path, info: dict) -> Path`; CLI `look progress`, `do progress-init`. Creates `retro-handheld/PROGRESS.md`, `retro-handheld/captures/` and `retro-handheld/.gitignore` containing `*`. Headings, in order: `Console`, `What I want to play`, `Plan`, `Done`, `Evidence`, `Pending`, `Backups`. Claude edits the file from there on. `look screen` and `do launch` save captures there when the folder exists, otherwise in the system temporary folder.

- [ ] **Step 1: Write the failing tests:** `test_creates_files_with_headings`, `test_existing_progress_is_never_overwritten`, `test_no_serial_or_card_id_written`, `test_gitignore_ignores_everything`, `test_look_progress_without_file_says_start`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** "Keep progress between sessions".

### Task 6: The three skills

**Files:** Create the three `SKILL.md`, `reference/{safety,evidence,failures}.md`, `tests/test_skills.py`.

**Interfaces:** Consumes the CLI from Tasks 1 to 5. Each skill calls `"${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py"` and links the references with `${CLAUDE_PLUGIN_ROOT}`.

Frontmatter descriptions, exactly:
- `connect`: "Connect an Android retro handheld to this computer over USB and find out why it is not detected. Use when setting up USB debugging or ADB, or when the console shows as missing, unauthorized or offline."
- `start`: "Plan and begin setting up an Android retro handheld such as an AYN Thor, or resume a setup already in progress. Use when someone has a new handheld, asks where to begin, or wants to continue."
- `test`: "Launch games on a connected Android retro handheld, look at the screen and explain failures. Use when checking that systems work, or when a game shows a black screen, closes, has no controls or runs slowly."

`allowed-tools` pre-approves `look` only, for `python3`, `python` and `py`.

Contents:
- `safety.md`: the ten rules of the spec.
- `evidence.md`: the levels *launched*, *on screen*, *playable*, with what proves each one. Playable means a button was pressed and a second capture shows the response.
- `failures.md`: a table of symptom, likely cause, how to check, fix. Include the cases solved on the Thor: folder access missing or granted only for the parent folder; core not downloaded; controller not mapped; encrypted 3DS file; incomplete arcade set; keys or firmware missing; out of memory; GPU driver; slow first load; damaged file.
- `connect`: data cable, developer options, USB debugging, accepting the prompt, `look devices`, `look info`, and what to do for each state. Stops for Linux handhelds. Mentions turning debugging off at the end.
- `start`: reads progress first; then `look info`, the profile notes, one question at a time about what the person wants to play and where their games are; writes the plan. For steps whose skill does not exist yet, it says so and offers to do them by hand under the same safety rules.
- `test`: one game per system, asks before taking over the screen, looks at every capture, records evidence, and stops each app it opened.

- [ ] **Step 1: Write the failing tests:** frontmatter begins on line 1 and has the exact descriptions; `SKILL.md` is under 150 lines; every `${CLAUDE_PLUGIN_ROOT}` path exists; every `handheld.py` subcommand mentioned is accepted by the parser; `allowed-tools` never contains ` do `; `safety.md` is linked by every skill; no file in the repository contains a `/home/`, `/mnt/e` or `gmail` string, apart from tests that define the check.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the skills and references.**
- [ ] **Step 4: Run the tests** and `claude plugin validate . --strict`. Expected: PASS, and `Validation passed`.
- [ ] **Step 5: Commit** "Add the connect, start and test skills".

### Task 7: README and automatic tests

**Files:** Create `README.md`, `.github/workflows/test.yml`.

README: what it does, what it will not do, requirements, the two install commands, the three skills with one example request each, supported consoles (AYN Thor Base: tested for this delivery's skills; any other Android handheld: untested), the first-run limitation from the spec, roadmap, licence. Say that the install commands work once the repository is public.

Workflow: `unittest` on `ubuntu-latest`, `macos-latest`, `windows-latest` with Python 3.9 and 3.13, `permissions: contents: read`.

- [ ] **Step 1: Write both files.**
- [ ] **Step 2: Run every test and the strict validation locally.** Expected: PASS. The Windows and macOS runs stay unverified until the repository is pushed; say so in the handoff.
- [ ] **Step 3: Commit** "Document the plugin and test it on three systems".

### Task 8: Real run on the AYN Thor

**Needs the owner:** console connected, not in use, and a yes before the first `do` command. Check first that no other session is driving it.

- [ ] **Step 1: Read-only.** `look devices`, `look info`, `look screen`. Expected: one device, two displays, two captures that match the real screens. Record the real manufacturer and model strings in `ayn-thor.json`, and a test that uses them.
- [ ] **Step 2: Controls.** In Android Settings, `do press` one entry by text, then `do key back`. Expected: the capture shows the entry opened, then the previous screen.
- [ ] **Step 3: Games.** One each for SNES (RetroArch), PS2 (NetherSX2), Dreamcast (Flycast) and DS (WatermelonDS, both screens). Expected: each reaches *on screen*; at least SNES reaches *playable*. Stop each app afterwards.
- [ ] **Step 4: Skills.** In a fresh `claude --plugin-dir plugins/retro-handheld-config` session, ask "is my console connected?" and "my SNES games show a black screen" without naming a skill. Expected: `connect` and `test` load by themselves.
- [ ] **Step 5: Fix what fails**, each with a test that reproduces it.
- [ ] **Step 6: Commit** "Verify delivery 1 on the AYN Thor". Report what was seen, and what was not tested.
