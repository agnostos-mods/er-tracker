"""Tries out a finished package on Windows:  python windows/package/check.py <folder>/er-tracker"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import winapi           # noqa: E402

INSIDE = r'''
import importlib.util, io, os, sys
root = sys.argv[1]
outside = [p for p in sys.path if not os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(root))]
assert not outside, outside
for name in ("zstandard", "Crypto", "pip"):
    assert importlib.util.find_spec(name) is None, name
import find, control, extract, tray, main, tracker
import common, extract_characters, extract_item_icons, extract_items, extract_map_symbols, extract_places, extract_tiles, find_maps, report
from gamefiles import cipher
from compression import zstd
from PIL import Image
assert extract.ROOT == root, extract.ROOT
assert cipher.unpack_zstd(zstd.compress(b"map")) == b"map"
# the example of the standard, FIPS 197
assert cipher.aes_ecb(bytes(range(16)), bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a")).hex() == "00112233445566778899aabbccddeeff"
out = io.BytesIO()
Image.new("RGBA", (64, 64), (1, 2, 3, 255)).save(out, "WEBP")
assert Image.open(out).size == (64, 64)
print("Everything can be loaded, and nothing from outside.")
'''


def main():
    root = os.path.abspath(sys.argv[1])
    exe = os.path.join(root, "Elden Ring Tracker.exe")
    with tempfile.TemporaryDirectory() as tmp:
        script = os.path.join(tmp, "inside.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(INSIDE)
        r = subprocess.run([exe, "-X", "utf8", "-B", script, root], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(r.stdout.decode("utf-8", "replace").strip())
        if r.returncode:
            sys.exit("The package does not work.")

        # Opened by a double click, in a new account: the tray has to come, and to go when told.
        os.makedirs(os.path.join(tmp, "er-tracker"))
        with open(os.path.join(tmp, "er-tracker", "settings.json"), "w") as f:
            json.dump({"welcomed": True}, f)
        tray = subprocess.Popen([exe], cwd=tmp, env={**os.environ, "APPDATA": tmp, "LOCALAPPDATA": tmp})
        end, window = time.monotonic() + 30, None
        while not (window := winapi.FindWindow("er-tracker-tray", None)):
            if tray.poll() is not None or time.monotonic() > end:
                tray.kill()
                sys.exit(f"The tray did not start: {tray.returncode}")
            time.sleep(0.2)
        time.sleep(2)
        winapi.PostMessage(window, winapi.WM_CLOSE, 0, 0)
        try:
            code = tray.wait(30)
        except subprocess.TimeoutExpired:
            tray.kill()
            code = "it did not end"
        if code:
            sys.exit(f"The tray did not close properly: {code}")
        print("The exe starts the tray, and it closes again.")


if __name__ == "__main__":
    main()
