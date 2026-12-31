"""Oodle decompression with the library that ships with the game, loaded through linoodle.

Neither of them is part of this repository: see Containerfile and ./er-tracker extract.
"""
import ctypes
import functools
import os


@functools.cache
def _library():
    path = os.environ.get("ER_LINOODLE")
    if not path:
        raise RuntimeError("ER_LINOODLE is not set: run this through ./er-tracker extract")
    call = ctypes.CDLL(path).OodleLZ_Decompress
    size, number, pointer = ctypes.c_int64, ctypes.c_int32, ctypes.c_void_p
    call.restype = size
    call.argtypes = [ctypes.c_char_p, size, pointer, size,      # from, to
                     number, number, number,                    # fuzz safe, check CRC, verbosity
                     pointer, size, pointer, pointer, pointer, size, number]
    return call


def decompress(data, size):
    out = ctypes.create_string_buffer(size)
    done = _library()(data, len(data), out, size, 1, 0, 0, None, 0, None, None, None, 0, 3)
    if done != size:
        raise ValueError(f"Oodle returned {done} bytes instead of {size}")
    return out.raw
