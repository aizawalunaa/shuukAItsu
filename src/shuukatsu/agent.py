"""AI thao tác trên trang mypage theo lệnh của người dùng. Không phụ thuộc Qt.

AI không chạm vào trang. Mỗi lượt nó nhận trang dưới dạng chữ có đánh số, và trả về một khối JSON
nói muốn làm gì với số nào (prompts/thao_tac). App kiểm tra rồi mới làm, bằng agent.js. Nút nào phải
hỏi người dùng thì do agent.js quyết định từ chính phần tử trên trang, không theo lời AI.
"""

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .redact import HIDDEN

MAX_TURNS = 20  # số lượt hỏi AI cho một lệnh
MAX_STEPS = 12  # số việc trong một lượt
KINDS = {"bam": "click", "dien": "fill", "chon": "choose"}


@dataclass
class Step:
    what: str  # click, fill, choose
    n: int
    text: str = ""


@dataclass
class Reply:
    steps: list[Step] = field(default_factory=list)
    done: str = ""
    ask: str = ""


@cache
def _script() -> str:
    text = (Path(__file__).parent / "agent.js").read_text(encoding="utf-8")
    return text[text.index("(function (request)") :].rstrip()


def script(action: str, **fields: object) -> str:
    return f"JSON.stringify({_script()}({json.dumps({'action': action, **fields})}))"


def read_reply(raw: str) -> Reply | None:
    """None nếu không đúng mẫu. AI đọc trang web nên câu trả lời này không đáng tin."""
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        data = json.loads(raw[start : end + 1], strict=False)  # AI hay xuống dòng thẳng trong chuỗi
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    kind, said = data.get("dang"), data.get("noi_dung")
    if kind in ("xong", "hoi"):
        if not isinstance(said, str) or not said.strip():
            return None
        return Reply(**{"done" if kind == "xong" else "ask": said.strip()})
    items = data.get("viec")
    if kind != "viec" or not isinstance(items, list) or not items:
        return None
    steps = []
    for item in items[:MAX_STEPS]:
        if not isinstance(item, dict):
            return None
        what, n, text = item.get("lam"), item.get("so"), item.get("chu", "")
        if not isinstance(what, str) or what not in KINDS or type(n) is not int or n < 1:
            return None
        if not isinstance(text, str) or (what == "dien" and not text):
            return None
        steps.append(Step(KINDS[what], n, text))
        if what == "bam":
            break  # số của trang cũ không còn đúng sau khi bấm
    return Reply(steps)


def has_hidden(text: str) -> bool:
    return HIDDEN in text
