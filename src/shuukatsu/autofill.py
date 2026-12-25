"""Khi nào được tự điền hồ sơ vào form đăng ký. Không phụ thuộc Qt để dễ test.

App chỉ điền. Mọi nút (次へ, 登録...), checkbox đồng ý và mật khẩu mới là việc của người dùng.
"""

import json
import time
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

from . import person
from .adapters import known_host
from .autologin import origin_of
from .diagnostics import Code

LEAST = 3  # form đăng ký hỏi ít nhất chừng này loại thông tin. Ít hơn thì có thể là ô tìm kiếm
AGAIN_SECONDS = 30
# Mục trong Hồ sơ mà trang hỏi nhưng người dùng chưa nhập
MISSING = {
    "school_type": "学校区分",
    "founder": "国立・公立・私立",
    "school": "学校名",
    "school_initial": "学校名 (カナ)",
    "school_pref": "学校の所在地",
    "faculty": "学部・研究科",
    "department": "学科・専攻",
    "bunri": "文理",
    "entrance": "入学年月",
    "graduation": "卒業年月",
    "field": "学科系統",
    "campus": "キャンパス",
    "lab": "研究室・ゼミ",
    "professor": "指導教員",
    "theme": "研究テーマ",
    "research": "研究内容",
    "hs_name": "高校名",
    "hs_entrance": "高校 入学年月",
    "hs_graduation": "高校 卒業年月",
}
MAX_AGAIN = 3
MAX_TOTAL = 10
WIPE_MS = 5000  # script lúc mở trang xóa trắng form thì chỉ trong khoảng này


_COUNT = "document.querySelectorAll('input:not([type=hidden]), select, textarea').length"
# Chạy register_page.js, ghi lại trên trang là đã thử, và không để lỗi của script bị nuốt mất.
# Ô nào đổi nội dung ngoài lúc app điền thì là người dùng đã động vào.
_RUN = """(() => {
  let result;
  if (!window.__shuukatsuTouched) {
    window.__shuukatsuTouched = new Set();
    const note = ({ target }) => {
      if (!window.__shuukatsuBusy && target.name) window.__shuukatsuTouched.add(target.name);
    };
    document.addEventListener("input", note, true);
    document.addEventListener("change", note, true);
  }
  window.__shuukatsuBusy = true;
  try { result = %s(%s); } catch (error) {
    const text = String(error.message).slice(0, 120);
    result = { form: false, fields: 0, filled: 0, empty: 0, error: text };
  } finally { window.__shuukatsuBusy = false; }
  window.__shuukatsuForm = { done: result.form || "error" in result, count: %s };
  return JSON.stringify(result);
})()"""
# Có ô nhập mà app chưa thử điền: lúc thử thì form chưa hiện ra, trang hiện thêm câu hỏi hay thay
# bằng bước sau mà không tải trang mới (ASP.NET UpdatePanel), hoặc dựng lại form làm mất phần đã
# điền. Phần này chỉ quyết định có chạy lại hay không, ô đã có nội dung thì không bao giờ bị ghi đè.
UNSEEN = f"""(() => {{
  const seen = window.__shuukatsuForm, count = {_COUNT}, parts = window.__shuukatsuParts;
  if (document.readyState === "loading" || !count) return false;
  if (!seen) return "new"; // cách thường (loadFinished) có thể đang chạy, nên chờ thêm một lượt
  if (!seen.done) return seen.count !== count;
  if (!parts) return false;
  const same = (el) => (el.name ? [...el.ownerDocument.getElementsByName(el.name)] : []);
  const tick = (el) => el.type === "radio" || el.type === "checkbox";
  const lost = ({{ el, was }}) => {{
    const now = el.isConnected ? el : same(el)[0];
    if (!now || window.__shuukatsuTouched.has(el.name)) return false;
    if (tick(now)) return !same(now).some((one) => one.checked);
    if (now.tagName === "SELECT") return now.selectedIndex !== was && now.selectedIndex <= 0;
    return !now.value;
  }};
  const early = Date.now() - parts.at < {WIPE_MS};
  if (parts.filled.some((one) => !one.el.isConnected && lost(one))) return true;
  if (early && parts.filled.length > 1 && parts.filled.every(lost)) return true;
  const loaded = (el) => el.name && [...el.options].some((o) => o.value) && el.selectedIndex <= 0 &&
    el.getClientRects().length && !window.__shuukatsuTouched.has(el.name) &&
    parts.sizes[el.name] !== `${{el.options.length}} ${{el.options[el.options.length - 1].text}}`;
  if ([...document.querySelectorAll("select")].some(loaded)) return true;
  const kinds = "input:not([type=hidden]):not([type=submit]):not([type=button]), select, textarea";
  return [...document.querySelectorAll(kinds)].some((el) =>
    el.name && el.getClientRects().length && !parts.shown.includes(el.name));
}})()"""
# Phân biệt các trang dùng chung một địa chỉ, cho Brake
NAMES = """[...new Set([...document.querySelectorAll("input:not([type=hidden]), select, textarea")]
  .filter((el) => el.getClientRects().length)
  .map((el) => el.name + (el.options ? el.options.length : "")))].sort().join()"""
LEAVE = "window.__shuukatsuForm = { done: true }; window.__shuukatsuParts = undefined; 0"


@cache
def _script() -> str:
    text = (Path(__file__).parent / "register_page.js").read_text(encoding="utf-8")
    return text[text.index("(function (request)") :].rstrip()


def script(
    who: dict[str, str], url: str, sure: bool, fresh: bool = False, past: bool | None = None
) -> str:
    """Script có chứa thông tin cá nhân: chỉ đưa thẳng vào trang, không log, không lưu.

    sure: đã biết đây là form đăng ký, nên trang chỉ hỏi một câu cũng điền.
    fresh: trang vừa tải xong, chưa ai chọn gì.
    past: trang trước hỏi 出身大学 (True) hay trường đang học (False), None nếu chưa biết.
    """
    request = {
        "person": person.for_page(who),
        "origin": origin_of(url),
        "least": 1 if sure else LEAST,
        "fresh": fresh,
        "past": past,
    }
    return _RUN % (_script(), json.dumps(request), _COUNT)


def trusted(url: str, home_url: str) -> bool:
    """Trang được tự điền: https, và là host của công ty hoặc của một hệ thống mypage đã biết."""
    if urlsplit(url).scheme != "https":
        return False
    return origin_of(url) == origin_of(home_url) or known_host(url)


def problem(result: dict) -> Code | None:
    """Điền hỏng thế nào, cho phần chẩn đoán. Không lấy lời báo lỗi: có thể kèm chữ của trang."""
    if "error" in result:
        return Code.AUTOFILL_FAILED
    if result["form"] and not result["filled"] and result["empty"] and not result.get("secret"):
        return Code.NOTHING_FILLED
    return None


def report(result: dict) -> str:
    if "error" in result:
        return (
            f"App gặp lỗi khi đọc trang này nên chưa điền, đã lưu mẫu để sửa ({result['error']})."
        )
    filled, empty = result["filled"], result["empty"]
    done = f"Đã điền {filled} ô (viền xanh). " if filled else ""
    if long := result.get("long"):
        texts = [
            f"{MISSING.get(x['kind'], x['kind'])} trong Hồ sơ có {x['length']} chữ, "
            f"form chỉ nhận {x['limit']}"
            for x in long
        ]
        return f"{done}{'; '.join(texts)}: app để trống, bạn rút gọn giúp."
    warning = ""
    if preset := result.get("preset"):
        warning = (
            f"Site tự chọn sẵn {', '.join(preset)}, không khớp Hồ sơ (viền cam). "
            "Bạn chọn lại cho đúng trước khi bấm nút."
        )
    if missing := result.get("missing"):
        now = [MISSING[k] for k in missing if k in MISSING]
        past = [MISSING[k[5:]] for k in missing if k.startswith("past:") and k[5:] in MISSING]
        asked = ", ".join(now + ([f"出身大学 ({', '.join(past)})"] if past else []))
        if asked:
            lacking = f"{done}Hồ sơ còn thiếu {asked}: nhập ở trang Hồ sơ rồi bấm Điền lại."
            return f"{lacking} {warning}".rstrip()
    if warning:
        return done + warning
    if result.get("secret"):
        return "Trang đặt mật khẩu: bạn tự nhập, app không động vào."
    if not filled:
        return "App chưa điền được ô nào trên trang này. Bạn tự điền trong khung web."
    left = f" Còn {empty} ô viền cam bạn tự điền." if empty else ""
    return f"Đã điền {filled} ô theo hồ sơ (viền xanh).{left} Bạn xem lại rồi tự bấm nút."


class Brake:
    """Có trang tự tải lại khi một ô bị đổi. Không để app và trang đó đẩy qua lại mãi.

    url có kèm tên các ô (NAMES): i-web, SNAR dùng một địa chỉ cho nhiều trang khác nhau của form.
    Chỉ đếm những lần tải liền nhau của cùng một trang.
    MAX_TOTAL chặn trường hợp hai trang thay nhau đẩy qua đẩy lại.
    """

    def __init__(self):
        self._loads: list[tuple[float, str]] = []

    def allow(self, url: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        page = url.partition("?")[0]
        self._loads = [(t, p) for t, p in self._loads if now - t < AGAIN_SECONDS]
        pages = [p for _, p in self._loads]
        in_a_row = next((i for i, p in enumerate(reversed(pages)) if p != page), len(pages))
        self._loads.append((now, page))
        return in_a_row < MAX_AGAIN and pages.count(page) < MAX_TOTAL
