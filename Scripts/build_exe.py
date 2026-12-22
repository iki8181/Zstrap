# -*- coding: utf-8 -*-
"""Build dist/Zstrap.exe with PyInstaller.

    pip install pyinstaller
    python Scripts/build_exe.py
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "zstrap", "Resources")


def main():
    if not shutil.which("pyinstaller"):
        print("pyinstaller not found: pip install pyinstaller")
        return 1
    sep = os.pathsep
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--windowed", "--onefile",
        "--name", "Zstrap",
        "--icon", os.path.join(RES, "zxoos_logo.ico"),
        "--add-data", "%s%sResources" % (RES, sep),
        "--paths", ROOT,
        os.path.join(ROOT, "Zstrap.py"),
    ]
    return subprocess.call(args, cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
