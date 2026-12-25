"""Cầu nối giữa vỏ HTML và Python, chạy qua QWebChannel. Chỉ gắn vào trang của vỏ.

Vỏ gọi `call(tên, tham số dạng JSON)`, Python đẩy dữ liệu về bằng signal `pushed(mảnh, JSON)`.
Tên nào không có trong ACTIONS, hoặc tham số sai kiểu, thì bỏ qua.
"""

import json

from PySide6.QtCore import QObject, QTimer, Signal, Slot

# Tên việc và kiểu của từng tham số
ACTIONS: dict[str, tuple[type, ...]] = {
    "ready": (),
    "slot": (int, int, int, int, int),  # ô trống dành cho mypage: x, y, rộng, cao, trượt mấy ms
    "go": (str,),  # home, dashboard, answers, person, register, settings
    "open": (int,),
    "mypage": (int,),
    "menu": (int, int, int),
    "add": (),
    "importExcel": (),
    "edit": (int,),
    "newFolder": (int,),  # công ty được tick sẵn, 0 là không có
    "saveFolder": (int, str, list),  # thư mục (0 là mới), tên, các công ty nằm trong đó
    "formClosed": (),
    "folderMenu": (int, int, int),
    "openFolder": (int, bool),
    "moveCompany": (int, int),  # công ty, thư mục. Thư mục 0 là ra danh sách chung
    "addEvent": (int,),  # 0 là chưa chọn công ty
    # công ty, việc, loại, nhóm, khối, ngày, giờ (trống là không có)
    "saveEvent": (int, str, str, str, str, str, str),
    "event": (int, str),  # done, open, hidden
    "labelMenu": (int, int, int),  # khối và nhóm của một sự kiện
    "exportCalendar": (),
    "track": (str,),  # khối: bun, ri, hoặc trống
    "topic": (str,),  # nhóm: intern, senko..., hoặc trống
    "showCompanies": (list, bool),  # số thứ tự các công ty, hiện hay ẩn trên dashboard
    "stageMenu": (int, int, int),
    "newAnswer": (),
    "openAnswer": (int,),
    "editAnswer": (int, int, str, int, str),  # lượt mở, công ty, câu hỏi, giới hạn, trả lời
    "saveAnswer": (int,),  # lượt mở
    "closeAnswer": (),
    "deleteAnswer": (int,),
    "helpAnswer": (int, str),  # lượt mở, việc nhờ AI: review, fit, draft
    "agreeHelp": (int, bool),  # lượt mở, đồng ý gửi cho AI hay không
    "stopHelp": (),
    "closeHelp": (int,),
    "keepHelp": (int,),  # lưu bản AI viết thành một câu mới
    "person": (str, str),
    "savePerson": (),
    "register": (str, str),  # tên công ty, link
    "finishRegister": (int,),
    "dropRegister": (int,),
    "moved": (int, bool),
    "calendar": (int,),
    "stage": (int, str),
    "rejectStage": (int,),
    "update": (int, str),  # công ty (0 là tất cả), khối (trống là cả hai)
    "updateMenu": (int, int, int),  # công ty, và chỗ mở menu
    "stopUpdate": (),
    "undo": (),
    "web": (str, int, int),  # nút của thanh web, và chỗ mở menu
    "side": (bool,),
    "chat": (bool,),  # mở, đóng ngăn AI
    "chatWidth": (int,),
    "sideWidth": (int,),
    "newChat": (),
    "openChat": (int,),
    "renameChat": (int, str),
    "deleteChat": (int,),
    "ask": (str, bool),
    "act": (str,),  # lệnh cho AI làm trên mypage
    "answerAi": (int, bool),  # việc AI đang xin phép, cho hay không
    "summarize": (bool,),
    "stopAi": (),
    "copy": (str,),
    "setting": (str, str),  # tên và giá trị, preferences.py chỉ nhận thứ có trong danh sách
    "testAi": (),
    "setupApi": (),  # hộp thoại Qt: địa chỉ, key, model
    "openData": (),
    "clearCache": (),
    "diagnostics": (bool,),  # bật, tắt ghi log chẩn đoán
    "viewLog": (),
    "clearLog": (),
    "reportBug": (),  # soạn bản báo lỗi và mở khung xem trước
    "sendReport": (str, str),  # tiêu đề, nội dung người dùng đã duyệt: mở trang tạo issue
    "setupDone": (),
    "saveCopy": (),
    "restoreCopy": (),
    "exportAnswers": (),
}


class Bridge(QObject):
    pushed = Signal(str, str)
    asked = Signal(str, list)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._last: dict[str, str] = {}

    @Slot(str, str)
    def call(self, name: str, raw: str) -> None:
        kinds = ACTIONS.get(name)
        try:
            args = json.loads(raw)
        except ValueError:
            return
        if kinds is None or not isinstance(args, list) or len(args) != len(kinds):
            return
        # type() chứ không isinstance: True cũng là int
        if any(type(arg) is not kind for arg, kind in zip(args, kinds, strict=True)):
            return
        # Có việc mở hộp thoại, tức là chờ người dùng. Trả lời trang trước rồi mới làm, không thì
        # cả vỏ đứng im.
        QTimer.singleShot(0, self, lambda: self.asked.emit(name, args))

    def push(self, name: str, data: object) -> None:
        """Giống hệt lần trước thì thôi, để vỏ không phải vẽ lại."""
        text = json.dumps(data, ensure_ascii=False)
        if self._last.get(name) != text:
            self._last[name] = text
            self.pushed.emit(name, text)

    def send(self, name: str, data: object) -> None:
        """Chuyện xảy ra một lần (thông báo, phím tắt), không gửi lại khi vỏ tải lại."""
        self.pushed.emit(name, json.dumps(data, ensure_ascii=False))

    def repeat(self) -> None:
        """Vỏ vừa tải lại: gửi lại mọi thứ."""
        for name, text in self._last.items():
            self.pushed.emit(name, text)
