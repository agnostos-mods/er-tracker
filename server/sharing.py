"""Opens the save without getting in the way of the game.

On Linux a file being read never hinders anyone. On Windows every open file says what others may
do with it meanwhile, and Python's own open() forbids renaming and deleting. Here everything is
allowed. One case remains: a program that itself refuses to share fails to open the file while it
is being read. So files are kept open only for the reading, and not read while they change.
"""
import os

if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    GENERIC_READ, SHARE_ALL, OPEN_EXISTING, NORMAL = 0x80000000, 1 | 2 | 4, 3, 0x80     # share: read, write, delete
    INVALID = ctypes.c_void_p(-1).value
    _create = ctypes.WinDLL("kernel32", use_last_error=True).CreateFileW
    _create.restype = wintypes.HANDLE
    _create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]

    def _opener(path, _flags):
        handle = _create(path, GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, NORMAL, None)
        if handle == INVALID:
            code = ctypes.get_last_error()
            raise OSError(None, ctypes.FormatError(code), path, code)   # becomes FileNotFoundError and the like
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY | os.O_NOINHERIT)
else:
    _opener = None


def open_shared(path):
    return open(path, "rb", opener=_opener)
