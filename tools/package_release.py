"""Упаковка проверенного EXE и чистых исходников. Запуск после build_windows.py."""

import hashlib
import re
import sys
import zipfile
from importlib.metadata import distribution
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gost_checker import __version__ as VERSION

DEST = ROOT / "dist" / f"v{VERSION}"
BASE = f"GOST-Checker-{VERSION}"
BINARY = BASE + "-win-x64"
SOURCE = BASE + "-source"
DEPS = ("PySide6-Essentials", "shiboken6", "python-docx", "lxml", "typing_extensions",
        "fpdf2", "pillow", "fonttools", "pyinstaller")


def source_files():
    names = {".gitattributes", ".gitignore", "main.py", "requirements.txt",
             "requirements-build.txt", "README.md", "CHANGELOG.md", "docs/RELEASE.md",
             "profiles/gost_7_32_2017.json", "tools/build_windows.py", "tools/package_release.py"}
    for pattern in ("src/gost_checker/**/*.py", "tests/*.py", "docs/images/*.png", "docs/images/*.ico",
                    "docs/badges/*.svg", "tools/licenses/*.txt"):
        names.update(path.relative_to(ROOT).as_posix() for path in ROOT.glob(pattern))
    for name in sorted(names):
        path = ROOT / name
        if not path.is_file() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"Недоступен файл {name}")
        if name.endswith(".svg"):
            ElementTree.parse(path)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for link in re.findall(r'(?:src="|href="|\]\()(\./[^")]+)', readme):
        if link[2:] not in names:
            raise ValueError(f"Неверная ссылка в README: {link}")
    if VERSION not in (ROOT / "docs/badges/version.svg").read_text(encoding="utf-8"):
        raise ValueError("Обновите значок версии.")
    for name in ("README.md", "docs/RELEASE.md"):
        if BINARY + ".zip" not in (ROOT / name).read_text(encoding="utf-8"):
            raise ValueError(f"Обновите имя архива в {name}")
    return sorted(names)


def notices(z):
    versions = [f"Python {sys.version.split()[0]}"]
    z.write(Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python.txt")
    for name in DEPS:
        pkg = distribution(name)
        versions.append(f"{name} {pkg.version}")
        for path in pkg.files or []:
            if "LicenseRef-Qt-Commercial" in path.name:
                continue
            if "/licenses/" in str(path) or path.name.endswith(".icc.LICENSE"):
                z.write(pkg.locate_file(path), f"licenses/{name}/{path.name}")
    for path in (ROOT / "tools/licenses").glob("*.txt"):
        z.write(path, "licenses/" + path.name)
    versions.extend(["", "Qt / PySide6 / Shiboken6 — LGPL-3.0",
                     "https://download.qt.io/official_releases/QtForPython/",
                     "https://download.qt.io/official_releases/qt/",
                     "https://code.qt.io/cgit/pyside/pyside-setup.git/",
                     "https://code.qt.io/cgit/qt/qtbase.git/",
                     "https://github.com/py-pdf/fpdf2",
                     "https://pyinstaller.org/"])
    z.writestr("licenses/COMPONENTS.txt", "\n".join(versions) + "\n")


def package():
    exe = DEST / (BINARY + ".exe")
    if not exe.is_file():
        raise SystemExit("Сначала выполните tools/build_windows.py")
    files = source_files()
    paths = [DEST / (name + ".zip") for name in (BINARY, SOURCE)]
    with zipfile.ZipFile(paths[0], "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, exe.name, compress_type=zipfile.ZIP_STORED)
        z.write(ROOT / "docs/RELEASE.md", "README.md")
        notices(z)
    with zipfile.ZipFile(paths[1], "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(ROOT / name, name)
    sums = []
    for path in paths:
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:
                raise ValueError(f"Повреждён архив {path}")
        with path.open("rb") as f:
            sums.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {path.name}")
    (DEST / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="ascii", newline="\n")
    print("\n".join(sums))


if __name__ == "__main__":
    package()
