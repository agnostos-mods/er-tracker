"""The few Windows functions the tray needs, called directly, so that nothing has to be installed."""
import ctypes
import os
import struct
import sys
import uuid
import winreg
from ctypes import POINTER, WINFUNCTYPE, Structure, byref, c_size_t, c_ssize_t, c_ubyte, c_uint64, c_void_p, sizeof
from ctypes.wintypes import (BOOL, DWORD, HANDLE, HICON, HINSTANCE, HMENU, HMODULE, HWND, INT, LONG, LPARAM, LPCWSTR, LPVOID,
                             MSG, POINT, UINT, WCHAR, WORD, WPARAM)

LRESULT = c_ssize_t
WNDPROC = WINFUNCTYPE(LRESULT, HWND, UINT, WPARAM, LPARAM)

user32, shell32, kernel32, ole32 = (ctypes.WinDLL(name, use_last_error=True) for name in ("user32", "shell32", "kernel32", "ole32"))


class WNDCLASS(Structure):
    _fields_ = [("style", UINT), ("proc", WNDPROC), ("clsExtra", INT), ("wndExtra", INT), ("instance", HINSTANCE),
                ("icon", HICON), ("cursor", HANDLE), ("background", HANDLE), ("menu", LPCWSTR), ("name", LPCWSTR)]


class NOTIFYICONDATA(Structure):
    _fields_ = [("size", DWORD), ("window", HWND), ("id", UINT), ("flags", UINT), ("message", UINT), ("icon", HICON),
                ("tip", WCHAR * 128), ("state", DWORD), ("stateMask", DWORD), ("info", WCHAR * 256), ("version", UINT),
                ("infoTitle", WCHAR * 64), ("infoFlags", DWORD), ("guid", c_ubyte * 16), ("balloonIcon", HICON)]


class JOBLIMITS(Structure):     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("processTime", c_uint64), ("jobTime", c_uint64), ("flags", DWORD), ("minSet", c_size_t), ("maxSet", c_size_t),
                ("processes", DWORD), ("affinity", c_size_t), ("priority", DWORD), ("scheduling", DWORD), ("io", c_uint64 * 6),
                ("processMemory", c_size_t), ("jobMemory", c_size_t), ("peakProcess", c_size_t), ("peakJob", c_size_t)]


def declare(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


RegisterClass = declare(user32, "RegisterClassW", WORD, POINTER(WNDCLASS))
CreateWindow = declare(user32, "CreateWindowExW", HWND, DWORD, LPCWSTR, LPCWSTR, DWORD, INT, INT, INT, INT, HWND, HMENU, HINSTANCE, LPVOID)
DestroyWindow = declare(user32, "DestroyWindow", BOOL, HWND)
DefWindowProc = declare(user32, "DefWindowProcW", LRESULT, HWND, UINT, WPARAM, LPARAM)
FindWindow = declare(user32, "FindWindowW", HWND, LPCWSTR, LPCWSTR)
PostMessage = declare(user32, "PostMessageW", BOOL, HWND, UINT, WPARAM, LPARAM)
PostQuitMessage = declare(user32, "PostQuitMessage", None, INT)
GetMessage = declare(user32, "GetMessageW", INT, POINTER(MSG), HWND, UINT, UINT)
DispatchMessage = declare(user32, "DispatchMessageW", LRESULT, POINTER(MSG))
TranslateMessage = declare(user32, "TranslateMessage", BOOL, POINTER(MSG))
RegisterWindowMessage = declare(user32, "RegisterWindowMessageW", UINT, LPCWSTR)
SetTimer = declare(user32, "SetTimer", c_size_t, HWND, c_size_t, UINT, LPVOID)
SetForegroundWindow = declare(user32, "SetForegroundWindow", BOOL, HWND)
AllowSetForegroundWindow = declare(user32, "AllowSetForegroundWindow", BOOL, DWORD)
GetCursorPos = declare(user32, "GetCursorPos", BOOL, POINTER(POINT))
GetSystemMetrics = declare(user32, "GetSystemMetrics", INT, INT)
CreatePopupMenu = declare(user32, "CreatePopupMenu", HMENU)
AppendMenu = declare(user32, "AppendMenuW", BOOL, HMENU, UINT, c_size_t, LPCWSTR)
TrackPopupMenu = declare(user32, "TrackPopupMenu", INT, HMENU, UINT, INT, INT, INT, HWND, LPVOID)
DestroyMenu = declare(user32, "DestroyMenu", BOOL, HMENU)
CreateIcon = declare(user32, "CreateIconFromResourceEx", HICON, ctypes.c_char_p, DWORD, BOOL, DWORD, INT, INT, UINT)
MessageBox = declare(user32, "MessageBoxW", INT, HWND, LPCWSTR, LPCWSTR, UINT)
NotifyIcon = declare(shell32, "Shell_NotifyIconW", BOOL, DWORD, POINTER(NOTIFYICONDATA))
GetModuleHandle = declare(kernel32, "GetModuleHandleW", HMODULE, LPCWSTR)
CreateMutex = declare(kernel32, "CreateMutexW", HANDLE, LPVOID, BOOL, LPCWSTR)
CreateJob = declare(kernel32, "CreateJobObjectW", HANDLE, LPVOID, LPCWSTR)
SetJobInformation = declare(kernel32, "SetInformationJobObject", BOOL, HANDLE, INT, LPVOID, DWORD)
AssignToJob = declare(kernel32, "AssignProcessToJobObject", BOOL, HANDLE, HANDLE)
CoInitialize = declare(ole32, "CoInitializeEx", LONG, LPVOID, DWORD)
CoCreate = declare(ole32, "CoCreateInstance", LONG, LPVOID, LPVOID, DWORD, LPVOID, POINTER(LPVOID))
FreeMemory = declare(ole32, "CoTaskMemFree", None, LPVOID)
ItemFromPath = declare(shell32, "SHCreateItemFromParsingName", LONG, LPCWSTR, LPVOID, LPVOID, POINTER(LPVOID))

WM_DESTROY, WM_CLOSE, WM_TIMER, WM_CONTEXTMENU, WM_USER, WM_APP = 0x02, 0x10, 0x113, 0x7B, 0x400, 0x8000
NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETVERSION = 0, 1, 2, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_SHOWTIP = 1, 2, 4, 0x10, 0x80
MF_GRAYED, MF_CHECKED, MF_SEPARATOR, MF_DEFAULT = 1, 8, 0x800, 0x1000
ERROR_ALREADY_EXISTS = 183


# -- child processes --------------------------------------------------------------------------

_job = None


def adopt(child):
    """Windows ends this child process, and those it starts, as soon as this process is gone."""
    global _job
    if _job is None:
        job = CreateJob(None, None)
        limits = JOBLIMITS(flags=0x2000)        # kill on close
        if not job or not SetJobInformation(job, 9, byref(limits), sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        _job = job
    if not AssignToJob(_job, int(child._handle)) and child.poll() is None:
        problem = ctypes.WinError(ctypes.get_last_error())
        child.kill()                            # better none than one that nobody can see
        raise problem


# -- dialogs ----------------------------------------------------------------------------------

def ask(title, text, window=None):
    """-> True for OK"""
    return MessageBox(window, text, title, 0x1 | 0x40 | 0x10000) == 1       # OK and Cancel, information, in front


def show_problem(title, text, window=None):
    MessageBox(window, text, title, 0x30 | 0x10000)


def guid(text):
    return (c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


FILE_DIALOG, FILE_DIALOG_CALLS = guid("dc1c5a9c-e88a-4dde-a5a1-60f82a20aef7"), guid("d57c7288-d4ad-4768-be02-9d969532d960")
SHELL_ITEM = guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")


def call(thing, number, *arguments):
    """Calls function `number` of a COM object, as numbered in the order of its definition. -> True if it worked"""
    table = ctypes.cast(thing, POINTER(POINTER(c_void_p)))[0]
    return WINFUNCTYPE(LONG, LPVOID, *(type(a) for a in arguments))(table[number])(thing, *arguments) >= 0


def choose_folder(title, start=None, window=None):
    """-> a folder, or None"""
    dialog, item, text = LPVOID(), LPVOID(), LPVOID()
    if CoCreate(FILE_DIALOG, None, 1, FILE_DIALOG_CALLS, byref(dialog)) < 0:
        raise OSError("Windows did not open its folder dialog")
    try:
        call(dialog, 9, DWORD(0x20 | 0x40 | 0x800))             # SetOptions: folders, real ones, that exist
        call(dialog, 17, LPCWSTR(title))                        # SetTitle
        if start and ItemFromPath(start, None, SHELL_ITEM, byref(item)) >= 0:
            call(dialog, 12, item)                              # SetFolder
            call(item, 2)                                       # Release
        item = LPVOID()
        if not call(dialog, 3, HWND(window)) or not call(dialog, 20, ctypes.pointer(item)):     # Show, GetResult
            return None
        try:
            if not call(item, 5, DWORD(0x80058000), ctypes.pointer(text)):      # GetDisplayName: the path
                return None
            path = ctypes.wstring_at(text.value)
            FreeMemory(text)
            return path
        finally:
            call(item, 2)
    finally:
        call(dialog, 2)


# -- starting at login ------------------------------------------------------------------------

RUN, NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "Elden Ring tracker"


def own_command():
    return f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'


def starts_at_login():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return winreg.QueryValueEx(key, NAME)[0] == own_command()
    except OSError:
        return False


def start_at_login(on):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, own_command())
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass


# -- the picture ------------------------------------------------------------------------------

def pin_icon(rgb, size):
    """The map pin of the Linux tray: a disc with a hole, running down to a point."""
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            hits = 0
            for sx in range(4):
                for sy in range(4):
                    u, v = (x + (sx + .5) / 4) / size - .5, (y + (sy + .5) / 4) / size
                    r = (u * u + (v - .37) ** 2) ** .5
                    hits += (r < .34 or .5 < v < .96 and abs(u) < .3 * (.96 - v) / .46) and r > .13
            row += bytes((*reversed(rgb), hits * 255 // 16))
        rows.append(bytes(row))
    mask = bytes((size + 31) // 32 * 4 * size)
    data = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0) + b"".join(reversed(rows)) + mask
    return CreateIcon(data, len(data), True, 0x30000, size, size, 0)
