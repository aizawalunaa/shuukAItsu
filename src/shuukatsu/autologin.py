"""Quyết định khi nào được tự đăng nhập. Không phụ thuộc Qt để dễ test.

Luật: chỉ bấm nút đăng nhập; gặp CAPTCHA, mã xác minh hoặc thất bại thì dừng;
mỗi lần mở chỉ thử 1 lần; tổng cộng 2 lần thất bại liên tiếp thì không tự thử nữa.
"""

import json
from dataclasses import dataclass
from enum import Enum
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

from .adapters import GENERIC, Adapter, company_folder, find_adapter, in_folder
from .diagnostics import Code

MAX_FAILS = 2
LOGGING_IN = "Đang đăng nhập..."


class Action(Enum):
    NONE = "none"
    FILL = "fill"  # điền, để người dùng tự bấm
    SUBMIT = "submit"  # điền và bấm nút đăng nhập


@dataclass
class Step:
    action: Action = Action.NONE
    message: str = ""
    problem: Code | None = None  # vì sao app chưa đăng nhập được, cho phần chẩn đoán


@cache
def _script() -> str:
    return (Path(__file__).parent / "login_page.js").read_text(encoding="utf-8")


def _call(request: dict) -> str:
    # Trả về JSON vì PySide không chuyển object JavaScript thành dict
    script = _script()
    start = script.index("(function (request)")  # bỏ phần chú thích đầu file
    return f"JSON.stringify({script[start:].rstrip()}({json.dumps(request)}))"


def parse_result(result: object) -> dict | None:
    """None nếu trang đã chuyển đi trước khi script trả kết quả."""
    return json.loads(result) if isinstance(result, str) and result else None


def _spec(adapter: Adapter) -> dict:
    return {
        "id": adapter.id_selector,
        "password": adapter.password_selector,
        "submit": adapter.submit_selector,
    }


def probe_script(adapter: Adapter) -> str:
    return _call({"action": "probe", "spec": _spec(adapter)})


def act_script(
    adapter: Adapter,
    action: Action,
    origin: str,
    login_id: str,
    password: str,
    folder: str = "",
    anywhere: bool = False,
) -> str:
    """Script có chứa mật khẩu: chỉ đưa thẳng vào trang, không log, không lưu.

    folder: phần đường dẫn của riêng công ty này, xem adapters.company_folder.
    anywhere: người dùng đã đồng ý điền dù form gửi tới địa chỉ khác.
    """
    return _call(
        {
            "action": action.value,
            "spec": _spec(adapter),
            "origin": origin,
            "loginId": login_id,
            "password": password,
            "folder": folder,
            "anywhere": anywhere,
        }
    )


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


class LoginFlow:
    """Trạng thái đăng nhập của một công ty trong lúc app đang mở."""

    def __init__(self, home_url: str, fails: int, terms_ok: bool, has_credentials: bool):
        self.home_origin = origin_of(home_url)
        self.home_folder = company_folder(home_url)
        self.fails = fails
        self.terms_ok = terms_ok
        self.has_credentials = has_credentials
        self.pending = False  # đã bấm, đang chờ kết quả
        self.attempted = False  # đã xử lý trang login trong lần mở này
        self.logged_in = False  # lần xử lý gần nhất đã vào được mypage
        self._waiting_terms = False

    def retry(self) -> None:
        """Người dùng chủ động yêu cầu thử lại."""
        self.pending = self.attempted = False
        self.fails = 0

    def on_home(self) -> None:
        """Người dùng mở công ty hoặc bấm ⌂. Lần trước vào được thì cho phép tự đăng nhập lại.

        Không tự đăng nhập lại ngay khi gặp trang login: site có thể đẩy qua lại giữa hai trang,
        hoặc người dùng vừa bấm đăng xuất.
        """
        if self.logged_in:
            self.attempted = False

    def not_submitted(self) -> None:
        """Đã định bấm nhưng chưa bấm được: không tính là một lần thất bại."""
        if self.pending:
            self.pending = False
            self.fails -= 1

    def on_page(self, page_url: str, probe: dict) -> Step:
        state = probe.get("state")
        if state == "login":
            return self._on_login_page(page_url, probe)
        if state == "otp":
            self.not_submitted()  # site đã nhận mật khẩu, chỉ còn chờ mã
            self.attempted = True
            return Step(
                message="Site yêu cầu mã xác minh. Bạn tự nhập trong khung web.",
                problem=Code.ONE_TIME_CODE,
            )
        logged_in = bool(probe.get("loggedIn"))
        doubtful = probe.get("captcha") or probe.get("error") or probe.get("passwords")
        if logged_in or (self.pending and not doubtful):
            self.terms_ok = self.terms_ok or (self._waiting_terms and logged_in)
            self._waiting_terms = self.pending = False
            self.attempted = self.logged_in = True
            self.fails = 0
            return Step()
        if self.pending:
            self.pending = False
            return Step(
                message="Chưa rõ đã đăng nhập được chưa. App đã dừng, bạn xem trong khung web.",
                problem=Code.LOGIN_UNSURE,
            )
        if probe.get("passwords") and not self.attempted and find_adapter(page_url) is not GENERIC:
            # Có ô mật khẩu mà selector của adapter không khớp: site đã đổi trang login
            return Step(problem=Code.LOGIN_FORM_NOT_FOUND)
        return Step()

    def _on_login_page(self, page_url: str, probe: dict) -> Step:
        if self.pending:
            self.pending = False
            if self.fails >= MAX_FAILS:
                return Step(message=self._blocked_message(), problem=Code.LOGIN_REJECTED)
            return Step(
                message="Đăng nhập không thành công. App đã dừng để tránh khóa tài khoản, "
                "bạn kiểm tra rồi tự đăng nhập trong khung web.",
                problem=Code.LOGIN_REJECTED,
            )
        if self.attempted:
            if self.logged_in:
                return Step(message="Bạn đang ở ngoài mypage. Bấm ⌂ để app đăng nhập lại.")
            return Step()
        self.attempted = True
        if not self.has_credentials:
            return Step(message="Chưa có login ID hoặc mật khẩu. Bấm Sửa để thêm.")
        if self.fails >= MAX_FAILS:
            return Step(message=self._blocked_message())
        origin = origin_of(page_url)
        if origin != self.home_origin or not origin.startswith("https://"):
            return Step(
                message="Trang login không cùng địa chỉ với URL đã lưu, hoặc không phải https. "
                "App không tự điền mật khẩu ở đây.",
                problem=Code.LOGIN_OTHER_ADDRESS,
            )
        if not in_folder(page_url, self.home_folder):
            return Step(
                message="Đây là trang login của công ty khác trong cùng hệ thống. "
                "App không tự điền mật khẩu ở đây.",
                problem=Code.LOGIN_OTHER_ADDRESS,
            )
        if probe.get("captcha"):
            return Step(
                message="Trang login có CAPTCHA. Bạn tự đăng nhập trong khung web.",
                problem=Code.CAPTCHA,
            )
        if not probe.get("hasId"):
            return Step(
                message="Không xác định được ô login ID. Bạn tự đăng nhập trong khung web.",
                problem=Code.ID_FIELD_NOT_FOUND,
            )
        button = probe.get("button", "")
        if not button:
            return Step(
                Action.FILL,
                "Đã điền sẵn, không chắc nút nào là đăng nhập. Bạn tự bấm.",
                Code.LOGIN_BUTTON_NOT_FOUND,
            )
        if "同意" in button and not self.terms_ok:
            self._waiting_terms = True
            return Step(
                Action.FILL,
                f"Đã điền sẵn. Nút 「{button}」 kèm việc đồng ý điều khoản nên lần đầu bạn tự bấm. "
                "Khi đã vào được mypage, những lần sau app sẽ tự bấm.",
            )
        self.pending = True
        self.fails += 1  # tính trước, thành công thì xóa; app có tắt giữa chừng vẫn không đếm thiếu
        return Step(Action.SUBMIT, LOGGING_IN)

    @staticmethod
    def _blocked_message() -> str:
        return (
            f"Đăng nhập đã thất bại {MAX_FAILS} lần nên app không tự thử nữa. "
            "Kiểm tra lại ID, mật khẩu, hoặc tự đăng nhập trong khung web."
        )
