"""Runs the real server against a made-up save:  python -m unittest discover test"""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from fake_save import ROOT, build_save

from main import own_address

FLAGS = [1045540000, 1045540001]
A = {"slot": 0, "name": "Alpha", "level": 9, "seconds": 3600}
B = {"slot": 3, "name": "Beta", "level": 50, "seconds": 7200}
JSON = {"Content-Type": "application/json"}


def until(check):
    end = time.monotonic() + 15
    while time.monotonic() < end:
        try:
            result = check()
        except OSError:
            result = None
        if result:
            return result
        time.sleep(0.1)
    raise AssertionError("timed out")


class Running(unittest.TestCase):
    """Every test starts its own server with the save A, B."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name
        self.save, self.data, self.state = (os.path.join(self.tmp, *p) for p in (
            ("EldenRing", "76561190000000000", "ER0000.sl2"), ("data",), ("state",)))
        os.makedirs(os.path.dirname(self.save))
        os.mkdir(self.data)
        with open(os.path.join(self.data, "markers.json"), "w") as f:
            json.dump({"markers": [{"id": f"m{i}", "name": f"Boss {i}", "cat": "boss", "flag": flag, "master": "M00",
                                    "px": 4000 + i * 900, "py": 5000} for i, flag in enumerate(FLAGS)]}, f)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.write([A, B])
        self.start()

    def write(self, characters, path=None):
        with open(path or self.save, "wb") as f:
            f.write(build_save(characters))

    def start(self):
        self.child = subprocess.Popen([sys.executable, os.path.join(ROOT, "server", "main.py"), "--saves", os.path.join(self.tmp, "EldenRing"),
                                       "--data", self.data, "--state", self.state, "--port", str(self.port), "--lan", "--poll", "0.2"],
                                      stdout=subprocess.DEVNULL)
        self.addCleanup(self.stop)
        until(lambda: self.get("/"))

    def stop(self):
        self.child.terminate()
        return self.child.wait(10)

    def ask(self, path, method="GET", host="127.0.0.1", headers=None, body=None):
        link = http.client.HTTPConnection(host, self.port, timeout=10)
        try:
            link.request(method, path, body, headers or {})
            r = link.getresponse()
            return r.status, r.headers, r.read().decode("utf-8", "replace")
        finally:
            link.close()

    def get(self, path, **more):
        return self.ask(path, **more)[0]

    def post(self, path, content, **headers):
        status, _, body = self.ask(path, "POST", headers={**JSON, **headers}, body=json.dumps(content))
        return status, body

    def events(self):
        """The messages of an open page, one after the other."""
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(link.close)
        link.request("GET", "/api/events")
        r = link.getresponse()
        self.addCleanup(r.close)
        event = None
        while line := r.readline().decode().rstrip("\n"):
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                yield event, json.loads(line[6:])
                r.readline()

    def now(self):
        return next(self.events())[1]


class Progress(Running):
    def test_a_new_save_is_sent_to_open_pages_and_the_character_being_played_shown(self):
        page = self.events()
        _, s = next(page)
        self.assertEqual([(c["name"], c["error"], c["found"]) for c in s["characters"]], [("Alpha", None, []), ("Beta", None, [])])
        self.assertIsNone(s["slot"])
        self.write([A, {**B, "seconds": 7300, "flags": FLAGS[1:]}])
        event, s = next(page)
        self.assertEqual((event, s["characters"][1]["found"], s["newlyFound"], s["slot"]), ("state", ["m1"], [{"slot": 3, "ids": ["m1"]}], 3))
        # picking another one survives the next autosave
        self.assertEqual(self.post("/api/saves", {"id": s["save"], "slot": 0})[0], 200)
        self.assertEqual(next(page)[1]["slot"], 0)
        self.write([A, {**B, "seconds": 7400, "flags": FLAGS}])
        s = next(page)[1]
        self.assertEqual((s["characters"][1]["found"], s["slot"]), (["m0", "m1"], 0))
        # and the character on screen may be deleted
        self.write([{**B, "seconds": 7400}])
        self.assertIsNone(next(page)[1]["slot"])

    def test_a_separate_save_can_be_picked_is_followed_and_stays_picked_after_a_restart(self):
        modded, past = os.path.join(os.path.dirname(self.save), "Modded.sl2"), time.time() - 60
        self.write([{**A, "level": 12, "seconds": 9000}], modded)
        os.utime(modded, (past, past))

        def pick(name):
            saves = json.loads(self.ask("/api/saves")[2])["saves"]
            return self.post("/api/saves", {"id": next(s["id"] for s in saves if s["name"] == name), "slot": None})[0]
        self.assertEqual(pick("Modded.sl2"), 200)
        self.assertEqual([c["level"] for c in self.now()["characters"]], [12])
        self.write([{**A, "level": 12, "seconds": 9100, "flags": FLAGS[:1]}], modded)
        until(lambda: self.now()["characters"][0]["found"] == ["m0"])
        os.utime(modded, (past, past))
        self.stop()
        self.start()
        self.assertEqual([c["level"] for c in self.now()["characters"]], [12])
        self.assertEqual(pick("ER0000.sl2"), 200)
        self.assertEqual(len(self.now()["characters"]), 2)

    def test_check_marks_reach_all_pages_and_survive_a_restart(self):
        page = self.events()
        next(page)
        self.assertEqual(self.post("/api/check", {"id": "m0", "on": True})[0], 200)
        self.assertEqual(next(page), ("checked", {"id": "m0", "on": True}))
        self.stop()
        self.start()
        self.assertEqual(self.now()["checked"], {"m0": True})
        self.post("/api/check", {"id": "m0", "on": False})
        self.assertEqual(self.now()["checked"], {})

    def test_damaged_check_marks_are_put_aside_not_overwritten(self):
        self.stop()
        path = os.path.join(self.state, "user-state.json")
        os.makedirs(self.state, exist_ok=True)
        with open(path, "w") as f:
            f.write('{"checked": {"m0"')
        self.start()
        self.assertEqual(self.now()["checked"], {})
        self.assertTrue(os.path.exists(path + ".unreadable"))


class Safety(Running):
    def test_paths_and_the_steam_id_never_reach_the_browser(self):
        with open(os.path.join(os.path.dirname(self.save), "Broken.sl2"), "wb") as f:
            f.write(b"BND4")
            f.truncate(28967888)
        listed = self.ask("/api/saves")[2]
        broken = next(s["id"] for s in json.loads(listed)["saves"] if s["name"] == "Broken.sl2")
        status, answer = self.post("/api/saves", {"id": broken, "slot": None})
        self.assertEqual(status, 400)
        everything = json.dumps(self.now()) + listed + answer
        self.assertNotIn("7656119", everything)
        self.assertNotIn(os.path.basename(self.tmp), everything)

    def test_malformed_requests_are_refused_and_do_not_stop_the_server(self):
        for path, status in (("/%zz", 404), ("/%00", 400), ("/%ff", 400), ("/..%2frequirements.txt", 403), ("/js", 404),
                             ("/..%2f..%2f..%2f..%2f..%2fetc/passwd", 403), ("/../webx", 403), ("/api/state", 404)):
            self.assertEqual(self.get(path), status, path)
        for body in ("", "no json", "[]", "{}", '{"id": []}', '{"id": "m0"}'):
            self.assertEqual(self.ask("/api/check", "POST", headers=JSON, body=body)[0], 400, body)
        self.assertEqual(self.ask("/api/check", "POST", headers=JSON, body=" " * 70000)[0], 400)
        self.assertEqual(self.ask("/", "HEAD")[2], "")
        self.assertEqual(self.get("/"), 200)

    def test_foreign_hosts_and_cross_site_writes_are_refused(self):
        mark = {"id": "m0", "on": True}
        for host in (f"evil.example:{self.port}", "localhost.evil.example", "127.0.0.1@evil.example", "127.0.0.1.evil.example", ""):
            self.assertEqual(self.get("/", headers={"Host": host}), 403, host)
        for host in ("localhost", "[::1]:8099", "192.168.1.5:8099"):
            self.assertEqual(self.get("/", headers={"Host": host}), 200, host)
        self.assertEqual(self.post("/api/check", mark, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.post("/api/check", mark, **{"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.post("/api/check", {**mark, "id": "nope"})[0], 400)
        self.assertEqual(self.post("/api/check", mark, Origin=f"http://127.0.0.1:{self.port}")[0], 200)
        self.assertIn("default-src 'self'", self.ask("/")[1]["Content-Security-Policy"])

    @unittest.skipUnless(own_address(), "no network")
    def test_other_devices_need_the_key(self):
        host, path = own_address(), os.path.join(self.state, "access-key")
        with open(path) as f:
            key = f.read().strip()
        for page in ("/", "/api/events", "/api/markers", "/?key=wrong", "/?key="):
            self.assertEqual(self.get(page, host=host), 401, page)
        self.assertEqual(json.loads(self.ask("/api/key")[2]), {"key": key})
        status, headers, _ = self.ask(f"/?key={key}", host=host)
        self.assertEqual((status, headers["Location"]), (302, "/"))
        cookie = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.get("/api/markers", host=host, headers=cookie), 200)
        self.assertEqual(self.get("/api/key", host=host, headers=cookie), 403)
        self.assertEqual(self.get("/", host=host, headers={"Cookie": "er_key=0000"}), 401)
        if os.name != "nt":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)


@unittest.skipIf(os.name == "nt", "systemd only")
class PassedSocket(Running):
    def start(self):
        """As systemd does it: the listening socket is already there, as number 3."""
        listening = socket.create_server(("127.0.0.1", self.port))

        def hand_over():
            os.dup2(listening.fileno(), 3)
            os.set_inheritable(3, True)         # when it already was number 3
        self.child = subprocess.Popen([sys.executable, os.path.join(ROOT, "server", "main.py"), "--saves", os.path.join(self.tmp, "EldenRing"),
                                       "--data", self.data, "--state", self.state], env={**os.environ, "LISTEN_FDS": "1"},
                                      stdout=subprocess.DEVNULL, preexec_fn=hand_over, close_fds=False)
        listening.close()
        self.addCleanup(self.stop)

    def test_it_answers_and_ends_when_told(self):
        self.assertEqual(until(lambda: self.get("/")), 200)
        self.assertEqual(self.stop(), 0)


if __name__ == "__main__":
    unittest.main()
