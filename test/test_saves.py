"""Tests of finding saves, and of `./er-tracker save` against stand-ins for systemctl and kdialog."""
import os
import re
import subprocess
import tempfile
import unittest

from fake_save import ROOT

from saves import by_last_use, list_saves
from sharing import open_shared

ID = "76561190000000000"


def put(path, magic=b"BND4", size=28967888, mtime=1000):
    """A sparse file of save size: only the beginning matters here."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(magic)
        f.truncate(size)
    os.utime(path, (mtime, mtime))


class Folders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.tmp = os.path.realpath(folder.name)
        cls.normal, cls.other = (os.path.join(cls.tmp, *p) for p in (("normal", "EldenRing"), ("other", "Roaming", "EldenRing")))
        put(os.path.join(cls.normal, ID, "ER0000.sl2"), mtime=1000)
        put(os.path.join(cls.normal, ID, "Modded.sl2"), mtime=2000)
        put(os.path.join(cls.normal, ID, "backup", "ER0000.sl2"), mtime=3000)
        put(os.path.join(cls.normal, ID, "ER0000.sl2.bak"))
        put(os.path.join(cls.normal, ID, "a", "b", "deep.sl2"))
        put(os.path.join(cls.normal, ID, "notes.sl2"), size=100)
        put(os.path.join(cls.normal, ID, "video.mkv"), magic=b"MKV!")
        put(os.path.join(cls.tmp, "copies", ID + "_old", "ER0000.sl2"))
        put(os.path.join(cls.other, ID, "ER0000.co2"))

    def test_saves_are_found_by_content(self):
        found = list_saves(self.normal)
        self.assertEqual([s.name for s in found], ["backup/ER0000.sl2", "Modded.sl2", "ER0000.sl2"])
        self.assertEqual({s.account for s in found}, {ID})
        self.assertEqual(list_saves(os.path.join(self.tmp, "nowhere")), [])
        self.assertEqual([s.name for s in list_saves(os.path.join(self.tmp, "copies"))], ["account_old/ER0000.sl2"])

    def test_the_save_played_or_picked_last_opens_first_a_backup_only_when_picked(self):
        found = list_saves(self.normal)

        def first(name=None, at=0):
            return by_last_use(found, lambda s: at if s.name == name else 0)[0].name
        self.assertEqual(first(), "Modded.sl2")
        self.assertEqual(first("ER0000.sl2", 2500), "ER0000.sl2")
        self.assertEqual(first("ER0000.sl2", 1500), "Modded.sl2")           # played since
        self.assertEqual(first("backup/ER0000.sl2", 4000), "backup/ER0000.sl2")

    def test_the_game_can_do_anything_with_a_save_that_is_being_read(self):
        path = os.path.join(self.tmp, "Zoë", "ER0000.sl2")
        put(path, magic=b"old", size=3)
        with open_shared(path) as f:
            with open(path, "r+b") as game:
                game.write(b"new")
            os.replace(path, path + ".bak")
            put(path, magic=b"next", size=4)
            os.remove(path + ".bak")
            self.assertEqual(f.read(), b"new")
        with self.assertRaises(FileNotFoundError):
            open_shared(path + ".bak")

    @unittest.skipIf(os.name == "nt", "the launcher is for Linux")
    def test_the_launcher_changes_the_folder_and_finds_the_way_back(self):
        tmp, normal, other = self.tmp, self.normal, self.other
        home, tools, log = (os.path.join(tmp, name) for name in ("home", "bin", "log"))
        os.mkdir(home)
        os.mkdir(tools)
        os.symlink(normal, os.path.join(tmp, "link"))
        for name, body in (("systemctl", f'echo "$*" >> {log}\ncase "$*" in *is-failed*) exit 1;; esac'),
                           ("curl", "exit 0"), ("kdialog", '[ -n "$CHOICE" ] && echo "$CHOICE"')):
            with open(os.open(os.path.join(tools, name), os.O_WRONLY | os.O_CREAT, 0o755), "w") as f:
                f.write(f"#!/bin/sh\n{body}\n")

        def run(*args, **env):
            return subprocess.run([os.path.join(ROOT, "er-tracker"), *args], capture_output=True, text=True,
                                  env={"HOME": home, "PATH": f"{tools}:{os.environ['PATH']}", **env})

        def content(path):
            with open(path) as f:
                return f.read()

        def reads(folder):
            unit = content(os.path.join(home, ".config/containers/systemd/er-tracker.container"))
            return f"Volume={folder}:/save/EldenRing:ro" in unit

        def location():
            return re.search("^saves=(.*)$", run("info").stdout, re.M)[1]

        self.assertIn("install first", run("save", other).stderr)
        self.assertEqual(run("install", ER_SAVE_DIR=normal).returncode, 0)
        self.assertEqual(location(), "normal")
        for choice in (other, os.path.dirname(other), os.path.join(other, ID), os.path.join(other, ID, "ER0000.co2")):
            r = run("save", choice)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("ER0000.co2", r.stdout)
            self.assertTrue(reads(other), choice)
            self.assertEqual(location(), "other")
        self.assertRegex(content(log), r"(?s)stop er-tracker\.socket.*daemon-reload.*start er-tracker\.socket")

        put(os.path.join(tmp, "a b", "ER0000.sl2"))
        for bad in (tools, os.path.join(tmp, "nowhere"), os.path.join(tmp, "a b")):
            self.assertEqual(run("save", bad).returncode, 1, bad)
        self.assertTrue(reads(other))                                       # a refused folder changes nothing

        self.assertEqual(run("save", "normal").returncode, 0)
        self.assertTrue(reads(normal))
        self.assertEqual(run("choose-save").stdout, "")                     # dialog cancelled
        self.assertEqual(location(), "normal")
        self.assertEqual(run("choose-save", CHOICE=other).returncode, 0)
        self.assertEqual(location(), "other")
        self.assertEqual(run("install", ER_SAVE_DIR=os.path.join(tmp, "link")).returncode, 0)
        run("save", other)
        self.assertEqual(run("save", "normal").returncode, 0)               # also when that folder is a link


if __name__ == "__main__":
    unittest.main()
