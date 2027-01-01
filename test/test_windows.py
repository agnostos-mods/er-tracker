"""Tests of the parts for Windows. Nearly all of them also run on Linux:  python -m unittest discover test"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "windows"))

import control
import extract
import find
from fake_save import build_save

ID = "76561190000000000"


def put(*path, text=""):
    path = os.path.join(*path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = os.path.join(folder.name, "With space é")


class Finding(Folder):
    def setUp(self):
        super().setUp()
        self.steam, self.library = (os.path.join(self.tmp, name) for name in ("Steam", "Games (D)"))
        written = self.library.replace("\\", "\\\\")
        put(self.steam, "steamapps", "libraryfolders.vdf", text=
            '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"Z:\\\\gone"\n\t\t"label"\t\t""\n\t}\n'
            f'\t"1"\n\t{{\n\t\t"path"\t\t"{written}"\n\t\t"apps"\n\t\t{{\n\t\t\t"1245620"\t\t"1"\n\t\t}}\n\t}}\n}}\n')

    def install(self, library, name):
        return os.path.dirname(put(library, "steamapps", "common", name, "Game", "regulation.bin"))

    def test_in_another_library_under_the_name_steam_gives(self):
        self.assertIsNone(find.find_game([self.steam]))
        game = self.install(self.library, "Ring")
        self.assertIsNone(find.find_game([self.steam]))
        put(self.library, "steamapps", "appmanifest_1245620.acf", text='"AppState"\n{\n\t"appid"\t\t"1245620"\n\t"installdir"\t\t"Ring"\n}\n')
        self.assertEqual(find.find_game([os.path.join(self.tmp, "nowhere"), self.steam]), game)

    def test_next_to_steam_without_any_list(self):
        game = self.install(os.path.join(self.tmp, "Other"), "ELDEN RING")
        self.assertEqual(find.find_game([os.path.join(self.tmp, "Other")]), game)
        self.assertEqual(find.game_in(os.path.dirname(game)), game)
        self.assertEqual(find.game_in(game), game)
        self.assertIsNone(find.game_in(self.tmp))

    def test_saves(self):
        with mock.patch.dict(os.environ, {"APPDATA": self.tmp}):
            self.assertIsNone(find.save_folder())
            os.makedirs(os.path.join(self.tmp, "EldenRing"))
            self.assertEqual(find.save_folder(), os.path.join(self.tmp, "EldenRing"))
        with mock.patch.dict(os.environ):
            os.environ.pop("APPDATA", None)
            self.assertIsNone(find.save_folder())

    @unittest.skipUnless(os.name == "nt", "needs a registry")
    def test_steams_own_entry(self):
        import winreg
        found = [(r"Software\Valve\Steam", "c:/program files (x86)/steam")]
        with mock.patch.object(winreg, "OpenKey", mock.MagicMock()), \
                mock.patch.object(winreg, "QueryValueEx", lambda *_: (found[0][1], 1)):
            self.assertEqual(set(find.steam_folders()), {r"c:\program files (x86)\steam"})
        find.steam_folders()            # whatever this PC has, no error


class Extracting(Folder):
    """The steps are stand-ins that note what they are given."""

    def setUp(self):
        super().setUp()
        self.game = os.path.dirname(put(self.tmp, "Game", "regulation.bin"))
        self.root, self.said = os.path.join(self.tmp, "er-tracker"), []
        for name, _ in extract.STEPS:
            self.step(name, "import os; print('é', os.environ['ER_GAME_DIR'], os.environ['ER_LINOODLE'])")
        self.step("report.py", "print('all good')")

    def step(self, name, code):
        put(self.root, "tools", name, text=code + "\n")

    def extract(self):
        extract.extract(self.game, self.said.append, self.root)

    def log(self):
        with open(os.path.join(self.root, "cache", "extract.log"), encoding="utf-8") as f:
            return f.read()

    def test_the_steps_are_those_of_linux(self):
        with open(os.path.join(ROOT, "er-tracker"), encoding="utf-8") as f:
            there = re.findall(r'^ +run (\w+\.py)(?: \|\| echo "(.*)")?$', f.read(), re.M)
        self.assertEqual(there, [(name, without or "") for name, without in extract.STEPS])

    def test_all_steps_run_in_order(self):
        with self.assertRaisesRegex(extract.Problem, "verified"):
            self.extract()
        dll = put(self.game, extract.OODLE)
        self.extract()
        self.assertEqual(re.findall(r"^== (.*)$", self.log(), re.M), [name for name, _ in extract.STEPS])
        self.assertEqual(self.log().count(f"é {self.game} {dll}"), len(extract.STEPS))
        self.assertIn("all good", self.said)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "web", "tiles")))

    def test_what_a_failure_means_depends_on_the_step(self):
        put(self.game, extract.OODLE)
        self.step("extract_characters.py", "raise SystemExit('no characters')")
        self.extract()
        self.assertIn("Characters skipped; everything else is fine.", self.said)
        self.step("find_maps.py", "raise SystemExit('no maps')")
        with self.assertRaisesRegex(extract.Problem, "no maps"):
            self.extract()
        self.assertNotIn("extract_items.py", self.log())


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WithSave(Folder):
    """A PC with one save and nothing set yet, except for a free port."""

    def setUp(self):
        super().setUp()
        self.normal, self.home = os.path.join(self.tmp, "Roaming", "EldenRing"), os.path.join(self.tmp, "Local", "er-tracker")
        self.save(self.normal)
        put(self.home, "settings.json", text=json.dumps({"port": free_port()}))
        env = mock.patch.dict(os.environ, {"APPDATA": os.path.dirname(self.normal), "LOCALAPPDATA": os.path.dirname(self.home)})
        env.start()
        self.addCleanup(env.stop)

    def save(self, folder, name="ER0000.sl2"):
        with open(put(folder, ID, name), "wb") as f:
            f.write(build_save([{"slot": 0, "name": "Alpha", "level": 9, "seconds": 3600}]))


class Controlling(WithSave):
    def setUp(self):
        super().setUp()
        self.c = control.Control()
        self.addCleanup(lambda: self.c.close())

    def test_start_stop_and_what_went_wrong(self):
        self.assertEqual(self.c.state, "stopped")
        self.c.start()
        first = self.c.server
        self.c.start()                                      # a second time changes nothing
        self.assertIs(self.c.server, first)
        self.assertEqual(self.c.state, "running")
        self.c.allow_phones(True)
        self.assertIsNot(self.c.server, first)
        self.assertIsNotNone(first.poll())
        self.assertTrue(control.Control().settings["lan"])

        other = control.Control()
        self.addCleanup(other.close)
        if os.name == "nt":                                 # elsewhere the port may be shared
            with self.assertRaisesRegex(extract.Problem, "Cannot listen"):
                other.start()
            self.assertEqual(other.state, "failed")
        self.c.server.kill()
        self.c.server.wait()
        self.assertEqual(self.c.state, "failed")
        self.c.start()
        self.c.stop()
        self.assertEqual(self.c.state, "stopped")

    def test_save_folder(self):
        other = os.path.join(self.tmp, "Modded", "EldenRing")
        self.save(other, "ER0000.co2")
        for chosen in (other, os.path.dirname(other), os.path.join(other, ID)):
            self.assertIn("ER0000.co2", self.c.read_saves_in(chosen))
            self.assertEqual(control.Control().settings["saves"], other)
        with self.assertRaises(extract.Problem):
            self.c.read_saves_in(os.path.join(self.tmp, "nowhere"))
        self.assertEqual(self.c.settings["saves"], other)   # a refused folder changes nothing
        self.c.read_saves_in(os.path.join(self.normal, ID))
        self.assertIsNone(self.c.settings["saves"])
        shutil.rmtree(self.normal)
        with self.assertRaisesRegex(extract.Problem, "No Elden Ring saves"):
            self.c.start()

    def test_settings_survive_nonsense(self):
        for text in ("", "[1]", "{"):
            put(self.home, "settings.json", text=text)
            self.assertEqual(control.Control().settings, control.DEFAULTS)

    def test_the_game_can_be_chosen_and_problems_of_the_extraction_are_told(self):
        game = os.path.dirname(put(self.tmp, "ELDEN RING", "Game", "regulation.bin"))
        with self.assertRaises(extract.Problem):
            self.c.choose_game(self.tmp)
        self.c.choose_game(os.path.dirname(game))
        self.assertEqual(self.c.game(), game)
        with self.assertRaisesRegex(extract.Problem, "verified"):
            self.c.extract()

    def test_phone_page(self):
        with mock.patch.object(control.socket, "gethostbyname_ex", lambda _: ("", [], ["127.0.1.1", "169.254.1.1", "192.168.7.7"])):
            self.assertRegex(self.c.phone_page(), r"^http://127\.0\.0\.1:\d+/phone\.html#([\d.]+,)*192\.168\.7\.7$")


@unittest.skipUnless(os.name == "nt", "Windows only")
class RealWindows(WithSave):
    def setUp(self):
        super().setUp()
        import winapi
        self.w = winapi

    def until(self, check):
        end = time.monotonic() + 30
        while not (result := check()):
            self.assertLess(time.monotonic(), end, "timed out")
            time.sleep(0.1)
        return result

    def test_children_end_with_the_tray_whatever_happens(self):
        parent = subprocess.Popen([sys.executable, "-c", "import sys, subprocess, time; sys.path.insert(0, sys.argv[1]); import winapi\n"
                                   "child = subprocess.Popen([sys.executable, '-c', 'import time; print(1, flush=True); time.sleep(60)'])\n"
                                   "winapi.adopt(child); time.sleep(60)", os.path.join(ROOT, "windows")], stdout=subprocess.PIPE)
        self.assertEqual(parent.stdout.readline().strip(), b"1")
        start = time.monotonic()
        parent.kill()
        parent.stdout.read()                                # ends when nobody holds the other side any more
        parent.stdout.close()
        parent.wait()
        self.assertLess(time.monotonic() - start, 20)

    def test_start_at_login(self):
        with mock.patch.object(self.w, "RUN", r"Software\er-tracker-test"):
            self.addCleanup(self.w.winreg.DeleteKey, self.w.winreg.HKEY_CURRENT_USER, r"Software\er-tracker-test")
            self.assertFalse(self.w.starts_at_login())
            for on in (True, True, False, False):
                self.w.start_at_login(on)
                self.assertEqual(self.w.starts_at_login(), on)

    def test_the_tray_starts_the_server_and_closes(self):
        root = os.path.join(self.tmp, "copy")
        for part in ("server", "tools", "windows"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(root, part),
                            ignore=shutil.ignore_patterns("__pycache__"), copy_function=shutil.copyfile)
        shutil.copy(os.path.join(ROOT, "data", "eventflag_bst.txt"), put(root, "data", "eventflag_bst.txt"))
        put(root, "data", "markers.json", text="{}")
        put(root, "web", "tiles", "manifest.json", text="{}")
        put(root, "web", "index.html")
        command = [sys.executable, os.path.join(root, "windows", "tray.py")]
        tray = subprocess.Popen(command)
        self.addCleanup(tray.kill)
        window = self.until(lambda: self.w.FindWindow("er-tracker-tray", None))
        if not os.environ.get("CI"):                        # there may be no taskbar there, and then no server
            self.until(control.Control().ready)
        self.w.PostMessage(window, self.w.WM_CLOSE, 0, 0)
        self.assertEqual(tray.wait(30), 0)


if __name__ == "__main__":
    unittest.main()
