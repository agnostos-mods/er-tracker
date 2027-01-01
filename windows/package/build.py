"""Puts the ZIP for Windows together:  python windows/package/build.py <folder to make>

    er-tracker/
      Elden Ring Tracker.exe    pythonw.exe of python.org, renamed; signed by the Python Software Foundation
      python314.dll, ...        what has to lie next to it
      python314._pth            where Python looks for modules; it looks nowhere else
      runtime/                  the rest of Python
      packages/                 Pillow, without the parts that are not used
      server/ tools/ web/ ...   the files of this repository

Uses the network: Python from python.org and Pillow from PyPI, both checked against the hashes here.
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERSION = "3.14.11"
PYTHON = f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-embed-amd64.zip"
SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
DLL = "python" + "".join(VERSION.split(".")[:2])
EXE = "Elden Ring Tracker.exe"
NEXT_TO_EXE = ("python3.dll", DLL + ".dll", "vcruntime140.dll", "vcruntime140_1.dll")
PARTS = ("server", "tools", "web", "windows", "data", "docs", "README.md", "LICENSE")
PATHS = (f"runtime/{DLL}.zip", "runtime", "windows/package", "windows", "server", "tools", "packages", "import site")
UNUSED = ("_avif", "_imagingcms", "_imagingft", "_imagingtk", "_imagingmath", "_imagingmorph")      # of Pillow


def put(folder, name, content):
    path = os.path.join(folder, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)


def add_python(folder, archive):
    names = []
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for name in z.namelist():
            if name.endswith("/") or name in ("python.exe", "python.cat", DLL + "._pth"):
                continue
            target = EXE if name == "pythonw.exe" else name if name in NEXT_TO_EXE else "runtime/" + name
            put(folder, target, z.read(name))
            names.append(target)
    missing = {EXE, DLL + ".dll", "vcruntime140.dll", f"runtime/{DLL}.zip", "runtime/_ctypes.pyd", "runtime/_zstd.pyd"} - set(names)
    if missing:
        sys.exit(f"Not in the Python package: {', '.join(sorted(missing))}")
    put(folder, DLL + "._pth", "\r\n".join((*PATHS, "")).encode())


def add_pillow(folder):
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps",
                        "--no-compile", "--only-binary=:all:", "--require-hashes", "--platform", "win_amd64",
                        "--python-version", VERSION.rpartition(".")[0], "--target", tmp,
                        "-r", os.path.join(ROOT, "windows", "requirements.txt")], check=True)
        shutil.copytree(tmp, os.path.join(folder, "packages"), ignore=shutil.ignore_patterns(
            "bin", "__pycache__", "*.pyi", *(name + ".*.pyd" for name in UNUSED)))


def add_tracker(folder):
    """Only what is committed: never map data or settings that happen to lie around here."""
    archive = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", "HEAD", *PARTS], check=True, stdout=subprocess.PIPE).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as t:
        for member in t:
            if member.isfile():
                put(folder, member.name, t.extractfile(member).read())


def refuse_names(folder, words):
    """`words` (separated by commas) must not appear anywhere, be it in a name or in a file."""
    words = [word.strip().lower().encode() for word in words.split(",") if len(word.strip()) >= 3]
    for place, _, files in os.walk(folder):
        for name in files:
            path = os.path.join(place, name)
            with open(path, "rb") as f:
                content = (path[len(folder):].encode() + b"\n" + f.read()).lower()
            if any(word in content for word in words):
                sys.exit(f"A name that must not get out is in {path[len(folder) + 1:]}")


def main():
    folder = os.path.join(os.path.abspath(sys.argv[1]), "er-tracker")
    if os.path.exists(folder):
        sys.exit(f"{folder} is already there")
    local = os.environ.get("ER_PYTHON_ZIP")         # a stand-in, for trying this out
    if local:
        with open(local, "rb") as f:
            archive = f.read()
    else:
        with urllib.request.urlopen(PYTHON, timeout=120) as answer:
            archive = answer.read()
        found = hashlib.sha256(archive).hexdigest()
        if found != SHA256:
            sys.exit(f"{PYTHON}\nhas the checksum {found}\ninstead of      {SHA256}")
    add_python(folder, archive)
    add_pillow(folder)
    add_tracker(folder)
    refuse_names(folder, os.environ.get("ER_KEEP_OUT", ""))
    size = sum(os.path.getsize(os.path.join(place, name)) for place, _, files in os.walk(folder) for name in files)
    print(f"{folder}: {size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
