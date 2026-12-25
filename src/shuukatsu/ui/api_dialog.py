"""Hộp thoại nối AI bằng API key. Key đi thẳng vào Credential Manager, vỏ HTML không thấy."""

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton

from .. import vault
from ..ai import MODEL_NAME, AIError, Runner
from ..ai_api import SERVICES, Api, clean_address, host, is_local
from ..i18n import t, translate
from ..store import Store
from .dialogs import FormDialog

LIST_WITHIN = 20  # giây


class _Listed(QObject):
    done = Signal(object, str)  # danh sách tên, hoặc None và lý do


class _List(QRunnable):
    def __init__(self, api: Api, runner: Runner):
        super().__init__()
        self.setAutoDelete(False)
        self.signals, self._api, self._runner = _Listed(), api, runner

    def run(self) -> None:
        try:
            self.signals.done.emit(self._api.models(self._runner), "")
        except AIError as error:
            self.signals.done.emit(None, str(error))
        except Exception as error:
            self.signals.done.emit(None, f"Lỗi khi gọi AI: {type(error).__name__}")


class ApiDialog(FormDialog):
    def __init__(self, parent, store: Store):
        intro = t(
            "Dùng được với mọi AI nhận kiểu API của OpenAI. Chữ trong mypage, ES và câu bạn hỏi sẽ "
            "được gửi tới dịch vụ này, đã lọc ID, mật khẩu và thông tin cá nhân trong Hồ sơ. Dịch "
            "vụ thường tính tiền theo lượng dùng, tách khỏi gói đăng ký hằng tháng."
        )
        super().__init__(parent, t("Nối AI bằng API key"), intro)
        self.setMinimumWidth(520)
        self._store = store
        self._pool = QThreadPool(self)
        self._task: _List | None = None
        self._runner: Runner | None = None

        self.service = QComboBox()
        for name, address in SERVICES.items():
            self.service.addItem(name, address)
        self.service.addItem(t("Khác"), "")
        self.address = QLineEdit(store.get_setting("api_url"), placeholderText="https://.../v1")
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.forget = QPushButton(t("Xóa key"))
        self.model = QComboBox(editable=True, maxVisibleItems=20)
        self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model.setEditText(store.get_setting("api_model"))
        self.look = QPushButton(t("Lấy danh sách"))
        self.note = QLabel(objectName="muted", wordWrap=True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)  # có câu báo lỗi của máy chủ AI

        self.form.addRow(t("Dịch vụ"), self.service)
        self.form.addRow(t("Địa chỉ"), self.address)
        self.form.addRow("API key", self._row(self.key, self.forget))
        self.form.addRow("Model", self._row(self.model, self.look))
        self.form.addRow(self.note)

        self.service.activated.connect(lambda _index: self._pick_service())
        self.address.textChanged.connect(lambda _text: self._show_address())
        self.forget.clicked.connect(lambda _=False: self._forget_key())
        self.look.clicked.connect(lambda _=False: self.find_models())
        for button in (self.forget, self.look):
            button.setAutoDefault(False)  # Enter trong ô là OK, không phải nút này
        if not self.address.text():
            self._pick_service()
        self._show_address()

    @staticmethod
    def _row(field, button) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(field, 1)
        row.addWidget(button)
        return row

    def _pick_service(self) -> None:
        self.address.setText(self.service.currentData())
        self.model.clear()
        self.model.setEditText("")
        self.key.clear()

    def _show_address(self) -> None:
        """Dịch vụ và chỗ báo key đi theo địa chỉ đang gõ."""
        address = clean_address(self.address.text())
        found = self.service.findData(address) if address else -1
        self.service.setCurrentIndex(found if found >= 0 else self.service.count() - 1)
        saved = self._has_key(address)
        self.forget.setVisible(saved)
        if saved:
            holder = t("để trống = giữ key đang lưu")
        else:
            holder = t("AI trên máy thường không cần key") if is_local(address) else ""
        self.key.setPlaceholderText(holder)
        warning = t(
            "Gemini API miễn phí: Google có thể cho người đọc nội dung bạn gửi. Nên dùng gói trả "
            "tiền."
        )
        self.note.setText(warning if address == SERVICES["Gemini"] else "")

    @staticmethod
    def _has_key(address: str) -> bool:
        try:
            return bool(address) and bool(vault.get_ai_key(host(address)))
        except Exception:  # Credential Manager bị chính sách của máy chặn
            return False

    def _forget_key(self) -> None:
        vault.delete_ai_key(host(clean_address(self.address.text())))
        self._show_address()

    # --- danh sách model ---
    def find_models(self) -> None:
        address = clean_address(self.address.text())
        if self._task is not None:
            return
        if not address:
            self._reject_input(self._bad_address())
            return
        typed = self.key.text().strip()
        api = Api(address, "", lambda: typed or vault.get_ai_key(host(address)))
        self._runner = Runner(LIST_WITHIN)
        self._task = _List(api, self._runner)
        self._task.signals.done.connect(self._on_models)
        self.look.setEnabled(False)
        self.note.setText(t("Đang hỏi danh sách model..."))
        self._pool.start(self._task)

    def _on_models(self, names: list[str] | None, error: str) -> None:
        self._task = None
        self.look.setEnabled(True)
        if not names:
            text = translate(error) if error else t("Dịch vụ này không đưa danh sách model.")
            self.note.setText(f"{text} {t('Bạn gõ tên model vào ô trên cũng được.')}")
            return
        typed = self.model.currentText()
        self.model.clear()
        self.model.addItems(names)
        self.model.setEditText(typed)
        self.note.setText(t("Có {n} model, bấm mũi tên ở ô Model để chọn.", n=len(names)))

    # --- lưu ---
    @staticmethod
    def _bad_address() -> str:
        return t("Địa chỉ phải bắt đầu bằng https://. Chỉ AI chạy trên máy này mới dùng http://.")

    def accept(self) -> None:
        address, model = clean_address(self.address.text()), self.model.currentText().strip()
        key = self.key.text().strip()
        if not address:
            self._reject_input(self._bad_address())
        elif not MODEL_NAME.fullmatch(model):
            self._reject_input(t("Cần có tên model."))
        elif key and not (key.isascii() and key.isprintable()):
            self._reject_input(t("API key có ký tự lạ, bạn chép lại nhé."))
        elif not key and not is_local(address) and not self._has_key(address):
            self._reject_input(t("Cần có API key."))
        else:
            if key:
                try:
                    vault.set_ai_key(host(address), key)
                except Exception as error:
                    text = t("Windows không cho lưu key ({error}).", error=type(error).__name__)
                    self._reject_input(text)
                    return
            self._store.set_setting("api_url", address)
            self._store.set_setting("api_model", model)
            super().accept()

    def done(self, result: int) -> None:
        if self._runner:
            self._runner.cancel()
        self.key.clear()
        self._pool.waitForDone(3000)
        super().done(result)
