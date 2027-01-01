"""Tests of the game file readers, with made-up files:  python -m unittest discover test"""
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tools")]

import fake_game as fake
from Crypto.Cipher import AES
from Crypto.PublicKey import RSA
from gamefiles import archives, cipher, containers, maps, params, texts, tiles


class Containers(unittest.TestCase):
    def test_compression(self):
        for method in (b"DFLT", b"ZSTD"):
            self.assertEqual(containers.unpack(fake.dcx(b"hello" * 99, method)), b"hello" * 99)
        self.assertEqual(containers.unpack(b"plain"), b"plain")
        with mock.patch("gamefiles.oodle.decompress", lambda body, size: body[::-1][:size]):
            self.assertEqual(containers.unpack(fake.dcx(b"abc", b"KRAK")), b"cba")

    def test_bundle(self):
        files = {"a.param": b"one", "b.fmg": b"two" * 20, "empty.txt": b""}
        self.assertEqual(containers.bundle(fake.bundle(files)[0]), files)
        self.assertEqual(containers.bundle(fake.dcx(fake.bundle(files)[0])), files)

    def test_textures(self):
        self.assertEqual(containers.textures(fake.tpf({"A": b"x" * 10, "Bb": b"yz"})), {"A": b"x" * 10, "Bb": b"yz"})


class Decryption(unittest.TestCase):
    """On Windows this is done without the packages that it is compared with here."""

    def test_aes(self):
        rng = fake.new_rng()
        for size in (0, 16, 160000):
            key, start, data = rng.randbytes(16), rng.randbytes(16), rng.randbytes(size)
            self.assertEqual(cipher.aes_ecb(key, AES.new(key, AES.MODE_ECB).encrypt(data)), data)
            key *= 2
            self.assertEqual(cipher.aes_cbc(key, start, AES.new(key, AES.MODE_CBC, start).encrypt(data)), data)
        with self.assertRaises(ValueError):
            cipher.aes_ecb(key, b"short")

    def test_public_keys(self):
        for pem in archives.PUBLIC_KEYS.values():
            key = RSA.import_key(pem)
            self.assertEqual(cipher.public_numbers(pem), (key.e, key.n))


class Parameters(unittest.TestCase):
    def test_fields(self):
        layout = params.Layout("BonfireWarpParam")
        wanted = {"eventflagId": 71000, "posX": -1.5, "textId1": 9, "dispMask00": 0, "dispMask01": 1}
        row = fake.random_rows(layout, [1], fake.new_rng(), **wanted)[1]
        self.assertEqual(layout.read(row, *wanted), wanted)
        self.assertEqual(struct.unpack_from("<I", row, layout.fields["eventflagId"][1])[0], 71000)

    def test_tables(self):
        with tempfile.TemporaryDirectory() as game:
            with open(os.path.join(game, "regulation.bin"), "wb") as f:
                f.write(fake.regulation({"Many": fake.table({1: b"abcd", 7: b"efgh"}), "One": fake.table({5: b"xyz"})}))
            found = params.load_tables(game)
            self.assertEqual(found["Many"].rows, [(1, b"abcd"), (7, b"efgh")])
            self.assertEqual((found["One"].row_size, found["One"].rows), (3, [(5, b"xyz")]))


class TextsAndMaps(unittest.TestCase):
    def test_texts(self):
        wanted = {1: "Lands Between", 2: "", 3: "Té", 90: "far"}
        self.assertEqual(texts.read_table(fake.fmg({**wanted, 4: None})), wanted)

    def test_map(self):
        m = maps.Map(fake.map_file({
            "MODEL_PARAM_ST": [], "EVENT_PARAM_ST": [fake.treasure(1, 4711)],
            "PARTS_PARAM_ST": [fake.part("c0000_0001", 2, (1, 2, 3), 77), fake.part("AEG", 13, (4, 5, 6))]}))
        self.assertEqual([m.name(p) for p in m.parts], ["c0000_0001", "AEG"])
        self.assertEqual(m.position(m.parts[1] + 0x20), (4, 5, 6))
        self.assertEqual(m.value("I", m.follow(m.parts[0], 0x60)), 77)
        self.assertEqual(m.value("i", m.follow(m.events[0], 0x20) + 0x10), 4711)


class ArchivesAndTiles(unittest.TestCase):
    def test_archive(self):
        rng, key = fake.new_rng(), fake.make_key()
        files = {f"/some/file{i}.bin": rng.randbytes(i * 37) for i in range(1, 30)}
        masks = {"MENU_MapTile_M00.mtmsk": b'<MapTileMaskList><MapTileMask id="203" mask="3" exists="1"/></MapTileMaskList>\0'}
        names = {f"MENU_MapTile_M00_L0_02_{row}_{code}.tpf.dcx": code.encode() for row in ("03", "04")
                 for code in ("00000000", "00000001", "00000003")}
        files[tiles.DIRECTORY], files[tiles.PICTURES] = fake.bundle(names, b"BHF4")
        files[tiles.MASKS] = fake.dcx(fake.bundle(masks)[0])
        with tempfile.TemporaryDirectory() as game, mock.patch.dict(archives.PUBLIC_KEYS, {"Data0": fake.public(key)}):
            fake.write_archive(game, "Data0", files, key, rng, encrypted=list(files)[::3])
            for _ in range(2):          # the second time from the cache
                a = archives.Archives(game, os.path.join(game, "cache"))
                for path, content in files.items():
                    self.assertEqual(a.read(path.upper().replace("/", "\\"))[:len(content)], content)
                self.assertFalse(a.has("/nothing"))
                # the picture with all bits where the table knows the cell, else the undiscovered one
                self.assertEqual({cell: m.name[-16:-8] for cell, m in tiles.discovered_tiles(a)["M00"].items()},
                                 {(2, 3): "00000003", (2, 4): "00000000"})
                a.close()

    def test_later_archive_wins(self):
        rng, keys = fake.new_rng(), {name: fake.make_key() for name in ("Data0", "DLC")}
        with tempfile.TemporaryDirectory() as game, \
                mock.patch.dict(archives.PUBLIC_KEYS, {name: fake.public(key) for name, key in keys.items()}):
            for name, key in keys.items():
                fake.write_archive(game, name, {"/event/common.emevd": name.encode()}, key, rng)
            a = archives.Archives(game)
            self.assertEqual(a.read("/event/common.emevd"), b"DLC")
            a.close()


if __name__ == "__main__":
    unittest.main()
