"""Thêm, sửa, xóa, import tài khoản. Cửa sổ chính nghe signal để đóng, mở lại trang web."""

import shutil
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, Signal
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox, QWidget

from .. import excel_import, scan, vault
from ..i18n import t
from ..paths import profile_dir
from ..store import Store
from . import theme
from .dialogs import AccountDialog, MappingDialog, RegisteredDialog


class AccountActions(QObject):
    changed = Signal()
    login_changed = Signal(int)  # URL, ID hoặc mật khẩu đã đổi
    deleting = Signal(int)  # phát trước khi xóa, để đóng trang web
    deleted = Signal(int)
    imported = Signal()
    add_event = Signal(int)

    def __init__(self, store: Store, window: QWidget):
        super().__init__(window)
        self._store, self._window = store, window

    def show_menu(self, account_id: int, position: QPoint, more=None) -> None:
        """more(menu): thêm mục riêng của cửa sổ đang dùng."""
        account = self._store.account(account_id)
        menu = QMenu(self._window)
        star = ("star", "Bỏ yêu thích") if account.favorite else ("star_fill", "Yêu thích")
        for icon, text, slot in (
            (*star, self.toggle_favorite),
            ("calendar", "Thêm sự kiện", self.add_event.emit),
            ("edit", "Sửa", self.edit),
            ("delete", "Xóa", self.confirm_delete),
        ):
            action = menu.addAction(theme.icon(icon), t(text))
            action.triggered.connect(lambda _=False, slot=slot: slot(account_id))
        if more:
            more(menu)
        menu.exec(position)

    def add(self) -> None:
        dialog = AccountDialog(self._window, self._store)
        if dialog.exec():
            account_id = self._store.add(**dialog.fields())
            self._save_password(account_id, dialog.password.text())
            self.changed.emit()

    def edit(self, account_id: int) -> None:
        dialog = AccountDialog(self._window, self._store, self._store.account(account_id))
        if dialog.exec():
            self.apply_edit(account_id, dialog.fields(), dialog.password.text())

    def start_registering(self, name: str, url: str) -> int:
        """Công ty chưa có tài khoản: có trong danh sách nhưng app không tự đăng nhập."""
        known = self._store.find(name)
        account_id = known.id if known else self._store.add(name, url)
        self._store.update(account_id, url=url, registering=True)
        self.changed.emit()
        return account_id

    def finish_registering(self, account_id: int, login_url: str = "") -> bool:
        account = self._store.account(account_id)
        dialog = RegisteredDialog(self._window, self._store, account, login_url or account.url)
        if not dialog.exec():
            return False
        self.apply_edit(account_id, dialog.fields(), dialog.password.text())
        return True

    def apply_edit(self, account_id: int, fields: dict[str, str], password: str) -> None:
        old = self._store.account(account_id)
        self._store.update(account_id, **fields)
        if password and fields["login_id"]:
            self._store.update(account_id, registering=False)
        self._save_password(account_id, password)
        if fields["url"] != old.url:
            self._store.update(account_id, terms_ok=False)  # site khác, điều khoản khác
            self._store.forget_top_page(account_id)
        if password or fields["url"] != old.url or fields["login_id"] != old.login_id:
            self._store.update(account_id, login_fails=0)
            self.login_changed.emit(account_id)
        self.changed.emit()

    def _save_password(self, account_id: int, password: str) -> None:
        if not password:
            return
        try:
            vault.set_password(account_id, password)
        except Exception as error:
            QMessageBox.warning(
                self._window,
                t("Mật khẩu"),
                t("Không lưu được vào Credential Manager ({error}).", error=type(error).__name__),
            )

    def confirm_delete(self, account_id: int) -> None:
        account = self._store.account(account_id)
        answer = QMessageBox.question(
            self._window,
            t("Xóa tài khoản"),
            t(
                "Xóa {name} khỏi app?\nMật khẩu đã lưu, phiên đăng nhập, các bản tóm tắt, "
                "phiên chat và sự kiện của công ty này cũng bị xóa.\n"
                "Câu trả lời trong Kho ES được giữ lại ở mục Dùng chung. Các bản sao lưu cũ "
                "vẫn còn bản tóm tắt và sự kiện, nhưng không có mật khẩu.\n"
                "Tài khoản trên site của công ty vẫn còn.",
                name=account.name,
            ),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.delete(account_id)

    def delete(self, account_id: int) -> None:
        self.deleting.emit(account_id)
        vault.delete_password(account_id)
        self._store.delete(account_id)
        scan.forget(account_id)
        # Trình duyệt còn giữ file cookie, nên thư mục được xóa ở lần mở app sau
        pending = self._store.get_setting("profiles_to_delete").split()
        self._store.set_setting("profiles_to_delete", " ".join([*pending, str(account_id)]))
        self.deleted.emit(account_id)

    def clean_deleted_profiles(self) -> None:
        left = []
        for account_id in self._store.get_setting("profiles_to_delete").split():
            folder = profile_dir(int(account_id))
            shutil.rmtree(folder, ignore_errors=True)
            if folder.exists():
                left.append(account_id)
        self._store.set_setting("profiles_to_delete", " ".join(left))

    def toggle_favorite(self, account_id: int) -> None:
        favorite = self._store.account(account_id).favorite
        self._store.update(account_id, favorite=not favorite)
        self.changed.emit()

    def import_excel(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self._window, t("Chọn file Excel"), "", "Excel (*.xlsx *.xlsm)"
        )
        if not path:
            return
        try:
            dialog = MappingDialog(self._window, excel_import.read_headers(path))
            if not dialog.exec():
                return
            result = excel_import.import_accounts(self._store, path, dialog.mapping())
        except Exception as error:  # không hiện nội dung lỗi: có thể kèm dữ liệu trong file
            QMessageBox.warning(
                self._window,
                "Import Excel",
                t(
                    "Không import được {file} ({error}).",
                    file=Path(path).name,
                    error=type(error).__name__,
                ),
            )
            self.changed.emit()
            return
        self.imported.emit()
        QMessageBox.information(self._window, "Import Excel", describe_result(result))


def describe_result(result: excel_import.Result) -> str:
    lines = [
        t(
            "Thêm {added} công ty, cập nhật {updated} công ty.",
            added=result.added,
            updated=result.updated,
        )
    ]
    if result.without_url:
        lines.append(t("Chưa có URL: {names}", names=", ".join(result.without_url)))
    if result.skipped_rows:
        rows = ", ".join(map(str, result.skipped_rows))
        lines.append(t("Bỏ qua dòng {rows} vì thiếu tên công ty.", rows=rows))
    lines.append(
        t(
            "Mật khẩu đã nằm trong Windows Credential Manager. "
            "Bạn có thể xóa cột mật khẩu khỏi file Excel."
        )
    )
    return "\n\n".join(lines)
