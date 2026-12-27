"""Запуск проверки документов DOCX по ГОСТ 7.32-2017."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from gost_checker.gui.main_window import main

if __name__ == "__main__":
    main()
