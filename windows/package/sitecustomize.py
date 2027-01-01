"""Makes "Elden Ring Tracker.exe" start the tray. That file is Python's own pythonw.exe, unchanged and
so still signed, under another name. Python loads this module at every start; with a script to run,
as for the server and the extraction, it does nothing.
"""
import sys

if len(sys.orig_argv) == 1:
    import os
    import runpy
    tray = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tray.py")
    sys.argv = [tray]
    code = 1
    try:
        runpy.run_path(tray, run_name="__main__")
        code = 0
    finally:
        os._exit(code)
