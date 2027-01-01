"""Decryption and Zstandard. On Linux by the packages pycryptodome and zstandard; on Windows by
Windows itself and Python's own library. Both packages contain compiled code without a signature,
which Windows may refuse to load (Smart App Control), so there they are not needed.
"""
import os

if os.name == "nt":
    import base64
    import ctypes
    from compression import zstd

    _bcrypt = ctypes.WinDLL("bcrypt")
    _handle, _ulong, _text = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p
    for _name, _arguments in (
            ("BCryptOpenAlgorithmProvider", (_handle, _text, _text, _ulong)),
            ("BCryptSetProperty", (_handle, _text, _text, _ulong, _ulong)),
            ("BCryptGenerateSymmetricKey", (_handle, _handle, _handle, _ulong, ctypes.c_char_p, _ulong, _ulong)),
            ("BCryptDecrypt", (_handle, ctypes.c_char_p, _ulong, _handle, _handle, _ulong, _handle, _ulong, _handle, _ulong)),
            ("BCryptDestroyKey", (_handle,)), ("BCryptCloseAlgorithmProvider", (_handle, _ulong))):
        getattr(_bcrypt, _name).argtypes, getattr(_bcrypt, _name).restype = _arguments, _ulong

    def _check(status):
        if status:
            raise OSError(f"Windows could not decrypt: error {status:#x}")

    def _aes(mode, key, start, data):
        if len(data) % 16 or start is not None and len(start) != 16:
            raise ValueError("AES works on blocks of 16 bytes")
        if not data:
            return b""
        algorithm, secret = _handle(), _handle()
        _check(_bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(algorithm), "AES", None, 0))
        try:
            _check(_bcrypt.BCryptSetProperty(algorithm, "ChainingMode", mode, len(mode) * 2 + 2, 0))
            _check(_bcrypt.BCryptGenerateSymmetricKey(algorithm, ctypes.byref(secret), None, 0, bytes(key), len(key), 0))
            try:
                out, done = ctypes.create_string_buffer(len(data)), _ulong()
                chain = ctypes.create_string_buffer(start, 16) if start is not None else None
                _check(_bcrypt.BCryptDecrypt(secret, bytes(data), len(data), None, chain, 16 if chain else 0,
                                             out, len(data), ctypes.byref(done), 0))
                return out.raw
            finally:
                _bcrypt.BCryptDestroyKey(secret)
        finally:
            _bcrypt.BCryptCloseAlgorithmProvider(algorithm, 0)

    def aes_ecb(key, data):
        return _aes("ChainingModeECB", key, None, data)

    def aes_cbc(key, start, data):
        return _aes("ChainingModeCBC", key, start, data)

    def public_numbers(pem):
        """-> (e, n). The key is two numbers, each with a tag and its length in front (PKCS #1)."""
        data = base64.b64decode("".join(line for line in pem.split("\n") if not line.startswith("-----")))

        def part(at, tag):
            if data[at] != tag:
                raise ValueError("not an RSA public key")
            length, at = data[at + 1], at + 2
            if length & 0x80:
                count = length & 0x7F
                length, at = int.from_bytes(data[at:at + count], "big"), at + count
            return at, at + length
        inside, _ = part(0, 0x30)
        n_start, n_end = part(inside, 0x02)
        e_start, e_end = part(n_end, 0x02)
        return int.from_bytes(data[e_start:e_end], "big"), int.from_bytes(data[n_start:n_end], "big")

    def unpack_zstd(data):
        return zstd.ZstdDecompressor().decompress(data)
else:
    import zstandard
    from Crypto.Cipher import AES
    from Crypto.PublicKey import RSA

    def aes_ecb(key, data):
        return AES.new(key, AES.MODE_ECB).decrypt(data)

    def aes_cbc(key, start, data):
        return AES.new(key, AES.MODE_CBC, start).decrypt(data)

    def public_numbers(pem):
        key = RSA.import_key(pem)
        return key.e, key.n

    def unpack_zstd(data):
        return zstandard.ZstdDecompressor().decompressobj().decompress(data)
