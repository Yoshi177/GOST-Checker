"""Сборка проверяемого автономного EXE для Windows x64."""

import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gost_checker import __version__ as VERSION


def build():
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize < 2**32:
        raise SystemExit("Для сборки нужен Python x64 под Windows x64.")

    from PyInstaller.utils.win32 import versioninfo as vi

    os.chdir(ROOT)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    name = f"GOST-Checker-{VERSION}-win-x64"
    dest = ROOT / "dist" / f"v{VERSION}"
    dest.mkdir(exist_ok=True, parents=True)
    number = (*map(int, VERSION.split(".")), 0)
    strings = {
        "FileDescription": "Проверка отчётов по ГОСТ 7.32-2017",
        "ProductName": "GOST Checker",
        "FileVersion": VERSION,
        "ProductVersion": VERSION,
        "InternalName": "GOST-Checker",
        "OriginalFilename": name + ".exe",
    }
    version = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=number, prodvers=number),
        kids=[
            vi.StringFileInfo([vi.StringTable("041904B0", [vi.StringStruct(k, v) for k, v in strings.items()])]),
            vi.VarFileInfo([vi.VarStruct("Translation", [1049, 1200])]),
        ],
    )
    with tempfile.TemporaryDirectory(prefix="gost-build-") as work:
        temp = Path(work)
        info = temp / "version.txt"
        info.write_text(str(version), encoding="utf-8")
        env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(temp / "cache"))
        subprocess.run([
            sys.executable, "-B", "-m", "PyInstaller", "--onefile", "--windowed",
            "--name", name, "--paths", str(ROOT / "src"), "--icon", str(ROOT / "docs/images/app.ico"),
            "--version-file", str(info), "--specpath", work,
            "--distpath", work, "--workpath", str(temp / "build"),
            "--exclude-module", "PyQt6", "--exclude-module", "numpy",
            "--exclude-module", "pandas", "--exclude-module", "torch",
            "--exclude-module", "matplotlib", "--log-level", "WARN", "main.py",
        ], env=env, check=True)
        exe = temp / (name + ".exe")
        actual = vi.read_version_info_from_executable(str(exe)).ffi
        if (actual.fileVersionMS, actual.fileVersionLS) != (number[0] << 16 | number[1], number[2] << 16):
            raise RuntimeError("Некорректная версия EXE")
        subprocess.run([str(exe), "--self-test"], check=True, timeout=90)
        shutil.copy2(exe, dest / exe.name)
        print(f"OK: {dest / exe.name}")


if __name__ == "__main__":
    build()
