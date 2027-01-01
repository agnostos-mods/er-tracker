"""Tests of when a changed save is read:  python -m unittest discover test"""
import os
import tempfile
import unittest
from unittest import mock

from fake_save import TABLE, build_save

import tracker


class Following(unittest.TestCase):
    def test_on_windows_a_save_is_not_read_while_it_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ER0000.sl2")
            with open(path, "wb") as f:
                f.write(build_save([{"slot": 0, "name": "Alpha", "level": 9, "seconds": 3600}]))
            os.utime(path, (1000, 1000))
            t = tracker.Tracker(tracker.World(tmp), tracker.Memory(tmp), TABLE, tmp)
            self.assertTrue(t.open_first())
            times = iter((3000, 3000))

            def wait(_seconds):         # the game writes again during the first wait only
                os.utime(path, (now := next(times), now))

            os.utime(path, (2000, 2000))
            with mock.patch.object(tracker, "WINDOWS", True), mock.patch("tracker.time.sleep", wait), \
                    mock.patch.object(t, "read", wraps=t.read) as read:
                t.look()
                read.assert_not_called()
                t.look()
                read.assert_called_once()
                t.look()
                read.assert_called_once()
            self.assertEqual(t.saved_at, 3000)


if __name__ == "__main__":
    unittest.main()
