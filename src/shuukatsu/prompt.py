"""Ghép câu gửi AI: luật ở file riêng, dữ liệu là JSON, đã lọc và cắt vừa.

Mỗi prompt là prompts/<tên>.v<số>.md, kèm .json nếu câu trả lời phải theo schema. Đổi nội dung thì
tạo file số mới. Đổi số của bản tóm tắt thì lần cập nhật sau AI đọc lại mọi công ty.
"""

import json
from datetime import datetime, timedelta, timezone
from functools import cache
from itertools import accumulate
from pathlib import Path

from . import i18n
from .ai import ANSWER_IN, Page
from .redact import redact, strip_url

FOLDER = Path(__file__).parent / "prompts"
SUMMARY = "tom_tat.v6"
QUESTION = "hoi.v3"
ACTION = "thao_tac.v3"
ES = "es.v3"
TEST = "thu.v1"
MAX_BYTES = 150_000  # agy tự cắt ở khoảng 191.580 byte mà không báo
LEAST = 20_000  # luôn dành cho trang chừng này, dù câu hỏi rất dài
CUT = "\n(…app đã cắt đoạn giữa…)\n"
JAPAN = timezone(timedelta(hours=9))
WEEKDAYS = "月火水木金土日"
_ORDER = {"thu": 0, "trang_dau": 1}  # thư đọc trước, danh sách thư và trang khác sau


class Prompt(str):
    """Chính là chữ gửi qua stdin, kèm từng phần cho AI nào nhận riêng được."""

    rules: str
    data: str
    schema: str  # JSON schema, trống là trả lời tự do
    pages: dict[str, str]  # id của trang -> chữ đã gửi, để kiểm câu gốc
    cut: frozenset[str]  # khóa của các thư chưa gửi trọn

    def __new__(cls, rules: str, data: str, schema: str, pages: dict[str, str], cut: set[str]):
        prompt = super().__new__(cls, f"{rules}\n\n{data}")
        prompt.rules, prompt.data, prompt.schema = rules, data, schema
        prompt.pages, prompt.cut = pages, frozenset(cut)
        return prompt


@cache
def _file(name: str) -> str:
    return (FOLDER / name).read_text(encoding="utf-8").strip()


def rules(name: str) -> str:
    return _file(f"{name}.md").replace("{{ngon_ngu}}", ANSWER_IN[i18n.language()])


def now_in_japan() -> datetime:
    return datetime.now(JAPAN)


def _today() -> str:
    now = now_in_japan()
    return f"<hom_nay>{now:%Y-%m-%d} ({WEEKDAYS[now.weekday()]}) {now:%H:%M}, giờ Nhật</hom_nay>"


def _safe(value, secrets: list[str]):
    """Lọc từng chuỗi, trước khi cắt và trước khi thành JSON."""
    if isinstance(value, str):
        return redact(value, secrets)
    if isinstance(value, dict):
        return {key: _safe(item, secrets) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_safe(item, secrets) for item in value]
    return value


def _json(value: object) -> str:
    """Dấu < thành chữ toàn giác, để chữ từ web không tự đóng được thẻ."""
    return json.dumps(value, ensure_ascii=False, indent=1).replace("<", "＜")


def _size(text: str) -> int:
    return len(_json(text).encode("utf-8")) - 2


@cache
def _cost(char: str) -> int:
    return _size(char)


def _head(text: str, room: int) -> str:
    """Phần đầu dài nhất mà vẫn vừa."""
    sizes = accumulate(map(_cost, text))
    return text[: next((i for i, size in enumerate(sizes) if size > room), len(text))]


def _fit(text: str, room: int) -> str:
    if _size(text) <= room:
        return text
    half = max(0, room - _size(CUT)) // 2
    return _head(text, half) + CUT + _head(text[::-1], half)[::-1]


def _shares(sizes: list[int], room: int) -> list[int]:
    """Chia chỗ: trang ngắn được gửi trọn, chỉ các trang dài nhất phải cắt."""
    shares = [0] * len(sizes)
    for left, i in enumerate(sorted(range(len(sizes)), key=sizes.__getitem__)):
        shares[i] = min(sizes[i], room // (len(sizes) - left))
        room -= shares[i]
    return shares


def _bundle(company: str, pages: list[Page], secrets: list[str], room: int):
    """(khối <du_lieu>, id -> chữ đã gửi, khóa các thư bị cắt)."""
    texts = [_safe(page.text, secrets) for page in pages]
    shares = _shares([_size(text) for text in texts], max(LEAST, room))
    items, sent, cut = [], {}, set()
    for n, (page, text, share) in enumerate(zip(pages, texts, shares, strict=True), 1):
        kept, title = _fit(text, share), _safe(page.title, secrets)
        if kept != text and page.key:
            cut.add(page.key)
        items.append(
            {
                "id": f"t{n}",
                "loai": page.kind,
                "tieu_de": title,
                "ngay_gui": page.sent,
                "bi_cat": kept != text,
                "chu": kept,
            }
        )
        sent[f"t{n}"] = f"{title}\n{kept}"
    data = {"cong_ty": _safe(company, secrets), "trang": items}
    return f"<du_lieu>\n{_json(data)}\n</du_lieu>", sent, cut


def _build(name: str, company: str, pages: list[Page], secrets: list[str], rest: list[str]):
    head, tail = rules(name), "\n\n".join(rest)
    room = MAX_BYTES - len(f"{head}{tail}".encode())
    room -= sum(200 + _size(page.title) for page in pages)  # tên trường, tiêu đề của từng trang
    data, sent, cut = _bundle(company, pages, secrets, room)
    return Prompt(head, f"{data}\n\n{tail}", _file(f"{name}.json"), sent, cut)


def build_summary(
    company: str, pages: list[Page], secrets: list[str], known: dict | None = None
) -> Prompt:
    """known: những gì đã báo cho người dùng, {"su_kien": [...], "tin": [...]}. Mỗi sự kiện có số
    của nó ("so"), để AI chỉ ra việc nào đã có.

    Mọi phần lấy từ trang hoặc người dùng gõ đều được lọc trong module này.
    """
    known = _safe(known or {"su_kien": [], "tin": []}, secrets)
    pages = sorted(pages, key=lambda page: _ORDER.get(page.kind, 2))
    rest = [
        f"<da_biet>\n{_json(known)}\n</da_biet>",
        _today(),
        "Điền JSON theo luật ở trên cho các trang trong <du_lieu>.",
    ]
    return _build(SUMMARY, company, pages, secrets, rest)


def build_question(
    company: str,
    pages: list[Page],
    question: str,
    secrets: list[str],
    history: list[tuple[str, str]] = (),
) -> Prompt:
    rest = [_talk(history, secrets), _today(), _typed("cau_hoi", question, secrets)]
    return _build(QUESTION, company, pages, secrets, rest)


def _talk(history: list[tuple[str, str]], secrets: list[str]) -> str:
    talk = [{"ai_noi": who, "chu": text} for who, text in _safe(list(history), secrets)]
    return f"<trao_doi>\n{_json(talk)}\n</trao_doi>"


def _typed(tag: str, text: str, secrets: list[str]) -> str:
    """Câu người dùng gõ, để ngoài JSON vì đây mới là lời của họ."""
    return f"<{tag}>{_safe(text, secrets).replace('<', '＜')}</{tag}>"


def build_action(
    company: str,
    task: str,
    page: dict,
    url: str,
    log: list[str],
    secrets: list[str],
    history: list[tuple[str, str]] = (),
) -> Prompt:
    """Một lượt của chế độ Thao tác. page: kết quả "look" của agent.js, log: các việc đã làm."""
    head = rules(ACTION)
    tail = "\n\n".join(
        [
            _talk(history, secrets),
            f"<da_lam>\n{_json(_safe(log, secrets))}\n</da_lam>",
            _today(),
            _typed("lenh", task, secrets),
        ]
    )
    look = {
        "cong_ty": _safe(company, secrets),
        "dia_chi": _safe(strip_url(url), secrets),
        "tieu_de": _safe(page["title"], secrets),
    }
    text = _safe(page["text"], secrets)
    room = MAX_BYTES - len(f"{head}{tail}{_json(look)}".encode()) - 200
    kept = _fit(text, max(LEAST, room))
    look |= {"bi_cat": bool(page.get("full")) or kept != text, "chu_va_nut": kept}
    data = f"<trang>\n{_json(look)}\n</trang>\n\n{tail}"
    return Prompt(head, data, _file(f"{ACTION}.json"), {}, set())


def build_es(
    work: str,
    company: str,
    about: str,
    bank: list[tuple[str, str]],
    question: str,
    limit: str,
    answer: str,
    secrets: list[str],
    before: str = "",
    excess: int = 0,
) -> Prompt:
    """AI giúp viết ES. about: những gì app biết về công ty, bank: (câu hỏi, câu trả lời) khác.

    before: bản AI vừa viết nhưng quá dài, excess: thừa bao nhiêu chữ. `pages` của kết quả giữ
    chữ đã gửi: cong_ty, cau_tra_loi, và k1, k2... theo thứ tự của bank.
    """
    head = rules(ES)
    answer, about = _safe(answer, secrets), _safe(about, secrets)
    rest = [
        _typed("cau_hoi", question, secrets),
        _typed("gioi_han", limit, secrets),
        f"<cau_tra_loi>\n{_json(answer)}\n</cau_tra_loi>",
    ]
    if before:
        before = _json(_safe(before, secrets))
        rest.append(f"<ban_truoc>\n{before}\n</ban_truoc>\nBản này thừa {excess} chữ.")
    rest.append(f"<lam>{work}</lam>")
    tail = "\n\n".join(rest)
    bank = _safe(bank, secrets)
    room = MAX_BYTES - len(f"{head}{tail}".encode()) - 500
    room -= sum(100 + _size(topic) for topic, _ in bank)
    shares = _shares([_size(about), *(_size(text) for _, text in bank)], max(LEAST, room))
    about = _fit(about, shares[0])
    kept, sent = [], {"cong_ty": about, "cau_tra_loi": answer}
    for n, ((topic, text), share) in enumerate(zip(bank, shares[1:], strict=True), 1):
        sent[f"k{n}"] = _fit(text, share)
        kept.append({"cau_hoi": topic, "tra_loi": sent[f"k{n}"]})
    data = (
        f"<cong_ty>\n{_json({'ten': _safe(company, secrets), 'trang': about})}\n</cong_ty>\n\n"
        f"<kho>\n{_json(kept)}\n</kho>\n\n{tail}"
    )
    return Prompt(head, data, _file(f"{ES}.json"), sent, set())
