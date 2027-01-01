"""The tracker's icon next to the clock, on Windows:  pythonw windows/tray.py

Quitting it, or anything else that ends it, ends the server too. The server only starts once the
icon is there, so it never runs unseen. What the menu entries do is in control.py.
"""
import os
import sys
import threading
import time
import traceback
from ctypes import byref, get_last_error, sizeof

import find
import winapi as w
from control import Control
from extract import Problem

TITLE = "Elden Ring tracker"
WINDOW = "er-tracker-tray"
COLOURS = {"running": (0xD8, 0xB4, 0x5A), "stopped": (0x8A, 0x8A, 0x8A), "failed": (0xE0, 0x5A, 0x5A)}
ICON, REFRESH, AGAIN = w.WM_APP + 1, w.WM_APP + 2, w.WM_APP + 3     # messages to the window
SELECTED, KEY_SELECTED = w.WM_USER, w.WM_USER + 1


class Tray:
    def __init__(self, control):
        self.control, self.busy, self.shown, self.there = control, None, None, False
        self.asking = False                     # a dialog is open
        self.news = []                          # from the working thread, to be shown by the window's
        size = w.GetSystemMetrics(49)           # of small icons
        self.icons = {state: w.pin_icon(rgb, size) for state, rgb in COLOURS.items()}
        self.proc = w.WNDPROC(self.message)     # kept, or it would be thrown away while Windows still calls it
        instance = w.GetModuleHandle(None)
        w.RegisterClass(byref(w.WNDCLASS(proc=self.proc, instance=instance, name=WINDOW)))
        self.taskbar_created = w.RegisterWindowMessage("TaskbarCreated")
        self.window = w.CreateWindow(0, WINDOW, TITLE, 0, 0, 0, 0, 0, None, None, instance, None)
        if not self.window:
            raise OSError(get_last_error(), "no window")
        w.SetTimer(self.window, 1, 2000, None)
        self.refresh()

    # -- the icon -----------------------------------------------------------------------------

    def icon(self, action, flags=0, **more):
        data = w.NOTIFYICONDATA(size=sizeof(w.NOTIFYICONDATA), window=self.window, id=1, flags=flags, message=ICON, **more)
        return bool(w.NotifyIcon(action, byref(data)))

    def status(self):
        return self.busy or {"running": f"Running on port {self.control.settings['port']}",
                             "failed": "Failed - see the log"}.get(self.control.state, "Stopped")

    def refresh(self):
        look = self.control.state, self.status()
        face = {"icon": self.icons[look[0]], "tip": f"{TITLE}\n{look[1]}"[:127]}
        flags = w.NIF_MESSAGE | w.NIF_ICON | w.NIF_TIP | w.NIF_SHOWTIP
        if not self.there:                      # at login the taskbar may come later than this
            self.there = self.icon(w.NIM_ADD, flags, **face)
            if self.there:
                self.icon(w.NIM_SETVERSION, version=4)
                if self.shown is None:
                    self.begin()
        elif look != self.shown:
            self.icon(w.NIM_MODIFY, flags, **face)
        if self.there:
            self.shown = look
        while self.there and self.news:
            self.notify(*self.news.pop(0))

    def notify(self, text, bad=False):
        if bad and len(text) > 200:             # does not fit into a notification
            self.dialog(w.show_problem, TITLE, text)
        else:
            self.icon(w.NIM_MODIFY, w.NIF_INFO, infoTitle=TITLE, info=text[:255], infoFlags=2 if bad else 1)

    # -- work ---------------------------------------------------------------------------------

    def run(self, doing, *steps):
        """Off the window's thread, so the menu stays usable. Texts that a step returns are shown."""
        if self.busy:
            return
        self.busy = doing

        def work():
            try:
                for step in steps:
                    if text := step():
                        self.news.append((text,))
            except Problem as problem:
                self.news.append((str(problem), True))
            except Exception:
                self.news.append((traceback.format_exc()[-600:], True))
            self.busy = None
            w.PostMessage(self.window, REFRESH, 0, 0)
        threading.Thread(target=work, daemon=True).start()
        self.refresh()

    def dialog(self, show, *arguments):
        """One at a time: the menu waits for the answer."""
        self.asking = True
        try:
            return show(*arguments, window=self.window)
        finally:
            self.asking = False

    def begin(self):
        if self.control.has_map():
            return self.run("Starting...", self.control.start, self.welcome)
        if self.dialog(w.ask, TITLE, "The map is made from your own copy of Elden Ring. Reading it takes a few minutes; "
                        "the game itself is not changed.\n\nRead it now?"):
            self.extract(self.control.start, self.welcome)

    def welcome(self):
        if not self.control.settings["welcomed"]:
            self.control.change(welcomed=True)
            return "Running. The icon is next to the clock, perhaps behind the small arrow. Click it to open the map."

    def extract(self, *then):
        if not self.control.game():
            folder = self.dialog(w.choose_folder, "Elden Ring was not found. Where is it installed?")
            if not folder:
                return
            try:
                self.control.choose_game(folder)
            except Problem as problem:
                return self.notify(str(problem), True)
        self.run("Reading the game files...", self.control.extract, *then)

    def open(self):
        if self.control.state == "running":
            os.startfile(self.control.url)
        else:
            self.run("Starting...", self.control.start, lambda: os.startfile(self.control.url))

    def phones(self):
        on = not self.control.settings["lan"]
        if on and not self.dialog(w.ask, TITLE, "Phones in your home network can then open the map, after scanning a code once.\n\n"
                                   "Windows may ask whether Python may be reached from the network. Allow it for private "
                                   "networks only."):
            return
        self.run("Working...", lambda: self.control.allow_phones(on))

    def choose_saves(self):
        folder = self.dialog(w.choose_folder, "Folder with the Elden Ring saves", self.control.settings["saves"] or find.save_folder())
        if folder:
            self.run("Changing the save folder...", lambda: self.control.read_saves_in(folder))

    def show_log(self):
        if os.path.exists(self.control.log):
            os.startfile(self.control.log)
        else:
            self.notify("There is no log yet.")

    def quit(self):
        self.control.close()
        if self.asking:                         # an open dialog would hold this process back
            self.icon(w.NIM_DELETE)
            os._exit(0)
        w.DestroyWindow(self.window)

    # -- the menu -----------------------------------------------------------------------------

    def menu(self):
        """[(text, action, usable, checked)], None for a line. The same as tray/er-tracker-tray."""
        c, idle = self.control, not self.busy and not self.asking
        on, lan, login = c.state == "running", c.settings["lan"], w.starts_at_login()
        return [
            (self.status(), None, False, False),
            None,
            ("Open map", self.open, on and idle, False),
            ("Stop" if on else "Start", lambda: self.run("Working...", c.stop if on else c.start), idle, False),
            None,
            ("Allow phones on the home network", self.phones, idle, lan),
            ("Connect a phone (QR code)", lambda: os.startfile(c.phone_page()), on and lan and idle, False),
            ("Start at login", lambda: w.start_at_login(not login), idle, login),
            None,
            ("Change the save folder...", self.choose_saves, idle, False),
            *([("Back to the normal save folder", lambda: self.run("Working...", lambda: c.read_saves_in(None)), idle, False)]
              if c.settings["saves"] else []),
            ("Update map data (after a game patch)", self.extract, idle, False),
            ("Show log", self.show_log, True, False),
            None,
            ("Quit (stops the tracker)", self.quit, True, False),
        ]

    def show_menu(self):
        entries, handle, at = self.menu(), w.CreatePopupMenu(), w.POINT()
        for number, entry in enumerate(entries, 1):
            if entry is None:
                w.AppendMenu(handle, w.MF_SEPARATOR, 0, None)
            else:
                text, _, usable, checked = entry
                w.AppendMenu(handle, (0 if usable else w.MF_GRAYED) | (w.MF_CHECKED if checked else 0), number, text)
        w.GetCursorPos(byref(at))
        w.SetForegroundWindow(self.window)      # or the menu would stay open when clicking elsewhere
        chosen = w.TrackPopupMenu(handle, 0x100 | 0x20 | 0x2, at.x, at.y, 0, self.window, None)     # tell which, upwards, right button
        w.DestroyMenu(handle)
        if chosen:
            entries[chosen - 1][1]()

    # -- messages from Windows ----------------------------------------------------------------

    def message(self, window, message, wparam, lparam):
        try:
            if message == ICON:
                event = lparam & 0xFFFF
                if event in (SELECTED, KEY_SELECTED) and not self.asking:
                    self.open() if self.control.state == "running" else self.run("Starting...", self.control.start)
                elif event == w.WM_CONTEXTMENU:
                    self.show_menu()
                return 0
            if message == AGAIN:                # started a second time
                if not self.asking:
                    self.open()
                return 0
            if message == self.taskbar_created: # the taskbar crashed and is back
                self.there = False
            if message in (REFRESH, w.WM_TIMER, self.taskbar_created):
                self.refresh()
                return 0
            if message == w.WM_CLOSE:
                self.quit()
                return 0
            if message == w.WM_DESTROY:
                self.icon(w.NIM_DELETE)
                w.PostQuitMessage(0)
                return 0
        except Exception:
            w.show_problem(TITLE, traceback.format_exc()[-1500:])
            return 0
        return w.DefWindowProc(window, message, wparam, lparam)

    def loop(self):
        message = w.MSG()
        while w.GetMessage(byref(message), None, 0, 0) > 0:
            w.TranslateMessage(byref(message))
            w.DispatchMessage(byref(message))


def main():
    w.user32.SetProcessDPIAware()               # a sharp icon and menu on a scaled screen
    _only_one = w.CreateMutex(None, False, r"Local\er-tracker-tray")
    if get_last_error() == w.ERROR_ALREADY_EXISTS:
        for _ in range(50):                     # the other one may just be starting
            if other := w.FindWindow(WINDOW, None):
                w.AllowSetForegroundWindow(0xFFFFFFFF)
                w.PostMessage(other, AGAIN, 0, 0)
                return
            time.sleep(0.1)
        return
    w.CoInitialize(None, 2)                     # for the folder dialog
    control = Control(adopt=w.adopt)
    try:
        Tray(control).loop()
    finally:
        control.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        w.show_problem(TITLE, traceback.format_exc()[-1500:])
        sys.exit(1)
