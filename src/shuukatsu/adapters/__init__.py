"""Adapter: mô tả trang login của từng hệ thống mypage. Cách thêm: skill add-mypage-adapter."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Adapter:
    """Chỉ mô tả. Không giữ mật khẩu, không bấm nút. Selector phải khớp đúng 1 phần tử."""

    name: str
    host: str = ""  # regex, khớp toàn bộ host
    path: str = ""  # regex, khớp từ đầu path
    id_selector: str | None = None
    password_selector: str | None = None
    submit_selector: str | None = None
    # Đăng nhập xong mà site để ở ngoài mypage: link phải bấm để vào, và đường dẫn của mypage
    enter: str = ""
    inside: str = ""
    # Nhiều công ty chung một host: phần đầu của đường dẫn cho biết là công ty nào
    shared: str = ""  # regex, host dùng chung
    folder: str = ""  # regex, khớp từ đầu path

    def matches(self, url: str) -> bool:
        parts = urlsplit(url)
        host = re.fullmatch(self.host, parts.hostname or "")
        return host is not None and re.match(self.path, parts.path) is not None


# Tìm ô type=password và nhãn ログインID/パスワード, xem login_page.js
GENERIC = Adapter("generic")

AXOL = Adapter(
    name="axol",
    host=r"axol\.jp",
    path=r"/zw/s/[^/]+/mypage(/|$)",
    shared=r"axol\.jp",
    folder=r"/zw/s/[^/]+/",
    id_selector='form[name="form1"] input[name="id"]',
    password_selector='form[name="form1"] input[type="password"][name="password"]',
    # Cạnh đó có link "ログイン" của マイナビ, không được khớp nhầm
    submit_selector='form[name="form1"] .login__item.origin button[type="submit"][name="submit"]',
)

# Nhiều công ty chung một host (mypage.<số>.i-webs.jp), một số có tên miền riêng
IWEB = Adapter(
    name="iweb",
    host=r"mypage\.\d+\.i-webs\.jp|[\w-]+\.i-web\.jpn\.com",
    shared=r"mypage\.\d+\.i-webs\.jp",
    folder=r"/[^/]+/",
    id_selector='form#formLogin input[name="gksid"]',
    password_selector='form#formLogin input[type="password"][name="gkspw"]',
    # Nút 新規登録 cũng có name="login", nên phải theo id
    submit_selector='form#formLogin input[type="button"]#loginbtn',
)

SNAR = Adapter(
    name="snar",
    host=r"[\w-]+\.snar\.jp",
    id_selector='form[name="form"] input[name="id"]',
    password_selector='form[name="form"] input[type="password"][name="password"]',
    submit_selector='form[name="form"] a.loginBtn',
    enter="マイページへ",  # đăng nhập từ trang 求人一覧 (/index.aspx) thì ở lại trang đó
    inside="/mypage/",
)

ADAPTERS = (AXOL, IWEB, SNAR)


def known_host(url: str) -> bool:
    """Host của một hệ thống mypage đã biết. Trang đăng ký có thể ở đường dẫn khác trang login."""
    host = urlsplit(url).hostname or ""
    return any(re.fullmatch(a.host, host) for a in ADAPTERS)


def find_adapter(url: str) -> Adapter:
    return next((a for a in ADAPTERS if a.matches(url)), GENERIC)


def company_folder(url: str) -> str:
    """/zw/s/sample_28/ với AXOL. Trống nếu host chỉ của một công ty, hoặc URL không nói rõ."""
    parts = urlsplit(url)
    for adapter in ADAPTERS:
        if adapter.shared and re.fullmatch(adapter.shared, parts.hostname or ""):
            found = re.match(adapter.folder, parts.path)
            return found[0] if found else ""
    return ""


def in_folder(url: str, folder: str) -> bool:
    return urlsplit(url).path.startswith(folder)
