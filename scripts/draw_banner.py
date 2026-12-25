"""Vẽ docs/assets/banner.png từ banner.html, bằng chính Chromium đi kèm app.

uv run python scripts/draw_banner.py
"""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

ASSETS = Path(__file__).parent.parent / "docs" / "assets"
SIZE = (1280, 640)  # cỡ GitHub muốn cho ảnh xem trước của repo


def main() -> int:
    os.environ["QT_SCALE_FACTOR"] = "1"
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
    app = QApplication(sys.argv)
    view = QWebEngineView()
    view.resize(*SIZE)

    def save() -> None:
        saved = view.grab().save(str(ASSETS / "banner.png"))
        app.exit(0 if saved else 1)

    view.loadFinished.connect(lambda _ok: QTimer.singleShot(1000, save))
    view.load(QUrl.fromLocalFile(str(ASSETS / "banner.html")))
    view.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
