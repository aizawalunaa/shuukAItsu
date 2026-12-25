"""Xuất dữ liệu ra file để dùng ở chỗ khác: lịch .ics, Kho ES dạng chữ."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from .. import ics
from ..i18n import t
from ..store import Answer, Event, Store
from ..view import View


def _write(parent: QWidget, title: str, path: Path, text: str) -> bool:
    try:
        path.write_text(text, encoding="utf-8", newline="")
    except OSError as error:
        QMessageBox.warning(parent, title, t("Không ghi được file: {error}", error=error.strerror))
        return False
    return True


def _ask_path(parent: QWidget, title: str, name: str, kind: str) -> Path | None:
    start = Path.home() / "Downloads" / name
    path, _ = QFileDialog.getSaveFileName(parent, title, str(start), kind)
    return Path(path) if path else None


def export_calendar(parent: QWidget, store: Store) -> None:
    moment = datetime.now()
    view = View.load(store)
    events = [
        e for e in store.events() if e.status == "open" and e.when() >= moment and view.shows(e)
    ]
    if not events:
        text = t("Không có sự kiện sắp tới nào để xuất.")
        QMessageBox.information(parent, t("Xuất lịch"), text)
        return
    name = f"shuukatsu-{moment:%Y%m%d}.ics"
    path = _ask_path(parent, t("Xuất lịch"), name, t("Lịch (*.ics)"))
    if path:
        write_calendar(parent, store, path, events)


def open_google_calendar(parent: QWidget, event: Event, company: str) -> None:
    """Mở bằng trình duyệt thường của người dùng, nơi đã đăng nhập Google sẵn."""
    url = QUrl.fromEncoded(ics.google_url(event, company).encode())
    if not QDesktopServices.openUrl(url):
        QMessageBox.warning(parent, "Google Calendar", t("Không mở được trình duyệt của máy."))


def write_calendar(parent: QWidget, store: Store, path: Path, events: list[Event]) -> None:
    names = {a.id: a.name for a in store.accounts()}
    if _write(parent, t("Xuất lịch"), path, ics.build(events, names)):
        QMessageBox.information(
            parent,
            t("Xuất lịch"),
            t(
                "Đã lưu {n} sự kiện vào {file}.\n\n"
                "Google Calendar: mở calendar.google.com trên máy tính, vào Cài đặt > Nhập và "
                "xuất, chọn file này. Nên nhập vào một lịch riêng và đặt thông báo cho lịch đó.",
                n=len(events),
                file=path.name,
            ),
        )


def answers_text(answers: list[Answer], names: dict[int, str]) -> str:
    """Xếp theo công ty, câu dùng chung ở đầu."""
    groups: dict[str, list[Answer]] = {}
    for answer in sorted(answers, key=lambda a: names.get(a.account_id, "")):
        groups.setdefault(names.get(answer.account_id, t("Dùng chung")), []).append(answer)
    parts = []
    for company, items in groups.items():
        parts.append(f"# {company}")
        parts += [
            f"## {a.topic} ({t('sửa {day}', day=a.updated_at[:10])})\n\n{a.text}" for a in items
        ]
    return "\n\n".join(parts) + "\n"


def export_answers(parent: QWidget, store: Store) -> None:
    answers = store.answers()
    if not answers:
        text = t("Kho ES chưa có câu trả lời nào.")
        QMessageBox.information(parent, t("Xuất Kho ES"), text)
        return
    name = f"kho-es-{datetime.now():%Y%m%d}.txt"
    if path := _ask_path(parent, t("Xuất Kho ES"), name, t("File chữ (*.txt)")):
        text = answers_text(answers, {a.id: a.name for a in store.accounts()})
        _write(parent, t("Xuất Kho ES"), path, text)


def open_issue(url: str) -> bool:
    """Mở trang tạo issue trong trình duyệt của người dùng. Địa chỉ đã mã hóa sẵn."""
    return QDesktopServices.openUrl(QUrl.fromEncoded(url.encode("ascii")))
