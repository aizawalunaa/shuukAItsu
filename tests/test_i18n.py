"""Mọi câu app có thể hiện ra đều phải có bản dịch tiếng Anh và tiếng Nhật."""

import ast
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from shuukatsu import ai, autofill, i18n, launch, person, prompt
from shuukatsu.excel_import import FIELDS
from shuukatsu.labels import DOUBTS, TOPICS, TRACKS
from shuukatsu.store import EVENT_KINDS, STAGES
from shuukatsu.ui import (
    chat_sessions,
    dashboard,
    language,
    page_agent,
    pages,
    shell_window,
    snapshot,
    theme,
)

SRC = Path(i18n.__file__).parent
SHELL = SRC / "ui" / "shell"
VIETNAMESE = re.compile(
    "[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]", re.I
)
HOLE = re.compile(r"\{(\w+)\}")
OTHERS = [name for name in i18n.LANGUAGES if name != i18n.SOURCE]
# Có câu ghép sẵn, hiện ra qua translate()
SPEAKERS = (
    "autologin.py",
    "autofill.py",
    "ai.py",
    "ai_api.py",
    "ui/ai_job.py",
    "ui/browser.py",
    "ui/mail_reader.py",
    "ui/session_host.py",
    "ui/updater.py",
)
# Chữ gửi cho AI, không hiện ra
FOR_AI = (
    "<<<",
    "Danh sách thư",
    "Trả lời bằng đúng một JSON",
    "Trả lời đúng câu hỏi.",
)
MAYBE_EMPTY = ("done", "left", "step")  # biến chứa cả một câu khác, xem test_long_messages


@pytest.fixture(autouse=True)
def back_to_vietnamese():
    yield
    i18n.choose(i18n.SOURCE)


def catalog(name: str) -> dict:
    return json.loads((SRC / "locale" / f"{name}.json").read_text(encoding="utf-8"))


def versions(found) -> list[str]:
    return found if isinstance(found, list) else [found]


def shell_words() -> set[str]:
    """Câu trong JS của vỏ: mọi t("..."), và mọi chuỗi có chữ Việt."""
    found = set()
    for path in SHELL.glob("*.js"):
        code = re.sub(r"(^|[ ;{},)]) *//.*$", "", path.read_text(encoding="utf-8"), flags=re.M)
        found |= {json.loads(f'"{m[1]}"') for m in re.finditer(r'\bt\("((?:[^"\\]|\\.)*)"', code)}
        strings = (json.loads(f'"{m[1]}"') for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"', code))
        found |= {text for text in strings if VIETNAMESE.search(text)}
    return found


def python_words() -> set[str]:
    """Câu viết thẳng trong t("...") ở Python."""
    found = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    found.add(first.value)
    return found


def listed_words() -> set[str]:
    """Câu nằm trong bảng, lúc hiện mới đưa vào t()."""
    now = datetime(2026, 12, 24, 9, 0)
    questions = shell_window.QUESTIONS
    problems = person.problems(dict.fromkeys(person.KEYS, "?"))
    return {
        *EVENT_KINDS.values(),
        *STAGES.values(),
        *TOPICS.values(),
        *TRACKS.values(),
        *FIELDS.values(),
        *theme.CHOICES.values(),
        *language.BUTTONS.values(),
        *snapshot.STATE_TEXTS.values(),
        *shell_window.STATUS_SAID.values(),
        *page_agent.WHY.values(),
        *questions,
        *questions.values(),
        *(title for title, _ in person.SECTIONS),
        *(e for _, fields in person.SECTIONS for *_, e in fields if re.search("[a-z]", e)),
        *problems.values(),
        *(name for name, _ in dashboard.group_events([], now)),
        pages.COMMON,
        launch.BROKEN,
        ai.CLAUDE_MODELS[""],
        "Mặc định của Codex",
        *DOUBTS.values(),
        *(f"{text}." for _, text in ai._KNOWN_ERRORS),
    }


def _filled(part: ast.expr) -> str:
    if isinstance(part, ast.Constant):
        return part.value
    return "" if getattr(part.value, "id", "") in MAYBE_EMPTY else "3"


def spoken_words() -> set[str]:
    """Thông báo của phần đăng nhập, điền form, đọc thư, AI. Chỗ ghép biến thì thay bằng số."""
    found = set()
    for name in SPEAKERS:
        tree = ast.parse((SRC / name).read_text(encoding="utf-8"))
        skipped = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef):
                skipped.add(id(getattr(node.body[0], "value", None)))  # docstring
            elif isinstance(node, ast.JoinedStr):
                skipped |= {id(part) for part in node.values}
            elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "").isupper():
                if name == "ai.py" or getattr(node.targets[0], "id", "") == "UNSEEN":
                    skipped |= {id(part) for part in ast.walk(node)}  # mẫu câu cho AI, mã JS
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t":
                skipped |= {id(part) for part in ast.walk(node)}  # đã có ở python_words
        for node in ast.walk(tree):
            if id(node) in skipped:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value
            elif isinstance(node, ast.JoinedStr):
                text = "".join(map(_filled, node.values))
            else:
                continue
            if VIETNAMESE.search(text) and not any(word in text for word in FOR_AI):
                found.add(text.strip())
    return found


@pytest.mark.parametrize("name", OTHERS)
def test_every_sentence_is_translated(name):
    known = catalog(name)
    wanted = shell_words() | python_words() | listed_words()
    assert len(wanted) > 300
    assert sorted(wanted - known.keys()) == []


@pytest.mark.parametrize("name", OTHERS)
def test_translations_fit_their_sentences(name):
    for text, found in catalog(name).items():
        for version in versions(found):
            assert set(HOLE.findall(version)) == set(HOLE.findall(text)), text
            assert not VIETNAMESE.search(version), text
            assert version.strip() == version and version, text
        if isinstance(found, list):
            assert len(found) == 2 and (HOLE.search(text) or text in ("Công ty", "Hạn chót")), text


def test_both_languages_have_the_same_sentences():
    first, *rest = (catalog(name).keys() for name in OTHERS)
    assert all(first == keys for keys in rest)


@pytest.mark.parametrize("name", OTHERS)
def test_messages_made_elsewhere_are_translated(name):
    i18n.choose(name)
    messages = spoken_words()
    assert len(messages) > 60
    left = {m: said for m in messages if VIETNAMESE.search(said := i18n.translate(m))}
    assert left == {}


@pytest.mark.parametrize("name", OTHERS)
def test_long_messages(name):
    """Câu ghép từ nhiều mảnh, đúng như các phần kia ghép."""
    long = [
        {"kind": "research", "length": 300, "limit": 200},
        {"kind": "theme", "length": 90, "limit": 50},
    ]
    seen = {"filled": 4, "empty": 2}
    messages = [
        autofill.report({**seen, "long": long}),
        autofill.report({**seen, "missing": ["school", "past:faculty"], "preset": ["性別"]}),
        autofill.report({**seen, "preset": ["性別", "国籍"]}),
        autofill.report(seen),
        autofill.report({"filled": 0, "empty": 0}),
        "Đang mở 架空, 株式会社 (1/3), đọc thư 2/5",
        "3 dòng mới, 2 thư mới, 1 sự kiện mới, 4 sự kiện mới của khối kia. Bỏ qua 2 thư cũ hơn.",
        "Đã tóm tắt, nhưng AI không trả về danh sách ngày.",
        "Không có gì mới. 2 thư bạn tự mở: 選考のご案内. Còn 3 thư, lần sau đọc tiếp.",
        "Chưa tóm tắt được: AI không trả lời sau 90 giây.",
    ]
    i18n.choose(name)
    for message in messages:
        assert not VIETNAMESE.search(i18n.translate(message)), i18n.translate(message)


def test_counting_and_joining():
    i18n.choose("en")
    assert [i18n.t("còn {n} ngày", n=n) for n in (1, 2)] == ["1 day left", "2 days left"]
    assert (i18n.t("Công ty"), i18n.t("Công ty", n=2)) == ("Company", "Companies")
    assert i18n.listed("a", "", "b") == "a, b"
    said = i18n.translate("1 dòng mới, 2 thư mới. Không tìm thấy hộp thư.")
    assert said == "1 new line, 2 new messages. Inbox not found."
    i18n.choose("ja")
    assert i18n.listed("a", "", "b") == "a、b"
    said = i18n.translate("1 dòng mới, 2 thư mới. Không tìm thấy hộp thư.")
    assert said == "新着1件、新着メール2通。受信箱が見つかりません。"
    assert i18n.translate("採用担当より 3件") == "採用担当より 3件"  # không phải câu của app
    assert i18n.translate("lạ, ") == "lạ, "  # không cắt mãi một câu kết thúc bằng dấu phẩy
    i18n.choose("xx")
    assert i18n.language() == "vi" and i18n.translate("Không có gì mới.") == "Không có gì mới."


@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("vi", ["T5, th.12", "Thứ Năm, 24 tháng 12", "tháng 12", "24/12", "24/12 09:05"]),
        ("en", ["Thu, Dec", "Thursday, 24 December", "Dec", "24 Dec", "24 Dec 09:05"]),
        ("ja", ["12月(木)", "12月24日(木)", "12月", "12/24", "12/24 09:05"]),
    ],
)
def test_dates(name, said):
    i18n.choose(name)
    when = datetime(2026, 12, 24, 9, 5)
    days = [i18n.day_about(when), i18n.long_day(when), i18n.month(when), i18n.short_day(when)]
    assert [*days, i18n.moment("2026-12-24 09:05")] == said


def test_ai_is_asked_in_the_chosen_language():
    i18n.choose("ja")
    pages = [ai.Page("t", "https://example.com", "本文")]
    for sent in (
        prompt.build_summary("架空", pages, []),
        prompt.build_question("架", pages, "?", []),
        prompt.build_es("gop_y", "架", "", [], "?", "400字", "本文", []),
        prompt.build_action("架", "?", {"title": "", "text": ""}, "https://example.jp", [], []),
    ):
        assert "tiếng Nhật" in sent.rules and "tiếng Việt" not in sent and "{{" not in sent
    assert chat_sessions.t("Tin mới") == "新着情報"
