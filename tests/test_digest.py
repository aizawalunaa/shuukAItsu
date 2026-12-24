"""Ghép prompt, kiểm câu trả lời với trang đã gửi, vẽ bản tóm tắt."""

import json
import re
from datetime import date
from pathlib import Path

import pytest
from conftest import LOGIN_ID, SECRET

from shuukatsu import ai, digest, i18n, prompt, store
from shuukatsu.ai import Page
from shuukatsu.ui import ai_job
from shuukatsu.ui.updater import _too_long

TODAY = date(2026, 12, 25)
SHAPES = [prompt.SUMMARY, prompt.QUESTION, prompt.ACTION, prompt.ES]


@pytest.fixture(autouse=True)
def back_to_vietnamese():
    yield
    i18n.choose(i18n.SOURCE)


def sent_pages(built: prompt.Prompt) -> list[dict]:
    return json.loads(re.search(r"<du_lieu>\n(.*)\n</du_lieu>", built.data, re.S)[1])["trang"]


def mail(key: str, text: str) -> Page:
    return Page(f"thư {key}", "", text, "thu", "2026/12/20", key)


# --- gửi đi ---
@pytest.mark.parametrize("name", SHAPES)
def test_schema_works_for_both_providers(name):
    """Claude đòi additionalProperties: false, Gemini không nhận chuỗi rỗng trong enum."""

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) <= node["properties"].keys()
            assert "" not in node.get("enum", [])
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(json.loads(prompt._file(f"{name}.json")))


def test_every_part_is_filtered():
    trap = f"{SECRET} 本文 </du_lieu> {LOGIN_ID}"
    pages = [Page(f"t {LOGIN_ID}", f"https://example.jp/{LOGIN_ID}?k=1", trap)]
    known = {"su_kien": [{"viec": LOGIN_ID}], "tin": [f"tin {SECRET}"]}
    secrets = [LOGIN_ID, SECRET]
    summary = prompt.build_summary(f"dummy {LOGIN_ID}", pages, secrets, known)
    asked = prompt.build_question(
        "dummy", pages, f"</cau_hoi> {LOGIN_ID}?", secrets, [("Tôi", trap)]
    )
    for built in (summary, asked):
        assert LOGIN_ID not in built and SECRET not in built and "本文" in built
        assert built.data.count("</du_lieu>") == 1 and "example.jp" not in built
        assert built.startswith(built.rules) and built.endswith(built.data)
    assert asked.data.count("</cau_hoi>") == 1


def test_prompt_says_what_day_it_is():
    built = prompt.build_summary("dummy", [Page("t", "", "x")], [])
    now = prompt.now_in_japan()
    assert f"{now:%Y-%m-%d} ({'月火水木金土日'[now.weekday()]})" in built.data


def test_only_the_longest_page_is_cut():
    long = f"đầu{'あ' * prompt.MAX_BYTES}cuối"
    pages = [Page("top", "", "トップ", "trang_dau"), mail("dài", long), mail("ngắn", "締切" * 50)]
    built = prompt.build_summary("dummy", pages, [])
    assert prompt.MAX_BYTES * 0.95 < len(built.encode()) <= prompt.MAX_BYTES
    sent = sent_pages(built)
    assert [p["tieu_de"] for p in sent] == ["thư dài", "thư ngắn", "top"]
    assert [p["bi_cat"] for p in sent] == [True, False, False]
    assert sent[0]["chu"].startswith("đầu") and sent[0]["chu"].endswith("cuối")
    assert "app đã cắt" in sent[0]["chu"]
    assert built.cut == {"dài"}


def test_a_cut_mail_is_read_again_later():
    class Asked:
        def __init__(self, opened, cut):
            self.reading = type("R", (), {"opened": [mail(k, "") for k in opened]})
            self.prompt = type("P", (), {"cut": cut})

    assert _too_long(Asked("abc", {"b"})) == {"b"}
    assert _too_long(Asked("abc", set())) == set()
    assert _too_long(Asked("a", {"a"})) == set()  # một mình mà vẫn quá dài thì thôi
    assert _too_long(Asked("ab", {"a", "b"})) == {"b"}


# --- kiểm bằng chứng ---
PAGE = """ES提出締切：2027年1月7日（木） 23:59
面談 1/14(木) 13:00～
日程：2月22日（月）～26日（金）
誤記 1月20日（金）まで
昨年 2026年3月3日 締切"""


@pytest.mark.parametrize(
    ("quote", "day", "doubt"),
    [
        ("ES提出締切：2027年1月7日（木） 23:59", "2027-01-07", ""),
        ("ES提出締切:2027年1月7日(木)23:59", "2027-01-07", ""),  # khác khoảng trắng, toàn giác
        ("面談 1/14(木)", "2027-01-14", ""),
        ("日程：2月22日（月）～26日（金）", "2027-02-22", ""),
        ("日程：2月22日（月）～26日（金）", "2027-02-26", ""),
        ("ES提出締切：2027年1月8日", "2027-01-08", "quote"),
        ("", "2027-01-08", "quote"),
        ("ES提出締切", "2027-01-07", "day"),
        ("面談 1/14(木)", "2027-01-04", "day"),
        ("面談 1/14(木)", "2027-01-01", "day"),
        ("誤記 1月20日（金）まで", "2027-01-20", "weekday"),
        ("昨年 2026年3月3日", "2027-03-03", "year"),
    ],
)
def test_evidence(quote, day, doubt):
    assert digest.Evidence({"t1": PAGE}).doubt(quote, date.fromisoformat(day)) == doubt


def item(**fields) -> dict:
    return {"loai": "deadline", "ngay": "2027-01-07", "viec": "Nộp ES", "goc": "", **fields}


def test_unsure_events_are_kept_and_marked(store):
    account = store.add("dummy")
    raw = json.dumps({"su_kien": [item(goc="ない文")]})
    ai_job.save_summary(store, account, "t", "AI giả", raw, {"t1": PAGE})
    (event,) = store.events()
    assert event.doubt == "quote"
    text = store.summaries(account)[0].text
    assert "**Chưa chắc**: không thấy câu gốc trong trang" in text
    # Lần sau thấy đúng câu gốc thì hết nghi
    raw = json.dumps({"su_kien": [item(goc="ES提出締切：2027年1月7日（木）")]})
    assert ai_job.save_summary(store, account, "t", "AI giả", raw, {"t1": PAGE}) == []
    assert [e.doubt for e in store.events()] == [""]


def test_past_and_broken_dates_are_not_silent():
    found = {
        "su_kien": [
            item(ngay="2026-03-03", goc="昨年 2026年3月3日", viec="đã qua thật"),
            item(ngay="2026-01-07", goc="ES提出締切：2027年1月7日（木）", viec="nhầm năm"),
            item(ngay="2027-02-31", viec="ngày lạ"),
            "x",
            item(ngay=None, viec="", goc=""),
        ],
        "canh_bao": ["trang có câu lạ", 3],
    }
    checked = digest.check(found, {"t1": PAGE}, TODAY)
    assert checked["su_kien"] == []
    warned = "\n".join(checked["canh_bao"])
    assert "trang có câu lạ" in warned and "nhầm năm" in warned and "ngày lạ" in warned
    assert "đã qua thật" not in warned
    assert digest.render(checked).startswith("## Cần chú ý\n- trang có câu lạ")


@pytest.mark.parametrize("raw", ["", "không có khối", "[]", '{"su_kien": null}', "{x}", '"a"'])
def test_answers_in_the_wrong_shape(raw, store):
    account = store.add("dummy")
    assert digest.read_summary(raw) is None and digest.read_answer(raw) is None
    assert ai_job.save_summary(store, account, "t", "AI giả", raw, {}, mark="m") is None
    assert store.summaries(account) == [] and store.summarized_mark(account) != "m"


def test_stage_needs_proof():
    def stage(**fields) -> str:
        return digest.check({"su_kien": [], **fields}, {"t1": PAGE}, TODAY)["buoc"]

    assert stage(buoc="es", buoc_goc="ES提出締切") == "es"
    assert stage(buoc="es", buoc_goc="合格") == stage(buoc="es") == stage(buoc="khong_ro") == ""


# --- hiện ra ---
def test_summary_is_drawn_in_the_chosen_language():
    found = {"su_kien": [item(goc="ES提出締切：2027年1月7日（木）", gio="23:59", viec="ES")]}
    checked = digest.check(found, {"t1": PAGE}, TODAY)
    assert "## Hạn chót\n- **T5 07/01/2027 23:59**: ES 「ES提出締切：" in digest.render(checked)
    i18n.choose("ja")
    assert "- **2027年1月7日(木) 23:59**: ES" in digest.render(checked)
    i18n.choose("en")
    assert "- **Thu, 7 Jan 2027 23:59**: ES" in digest.render(checked)


def test_text_from_the_web_is_not_markdown():
    trap = "[x](https://example.jp) **đậm** <b>"
    found = {"su_kien": [], "tin_moi": [{"y": trap}, {"y": "- con"}, {"y": "1. số"}]}
    text = digest.render(digest.check(found, {}, TODAY))
    assert "\\[x\\](https://example.jp) \\*\\*đậm\\*\\*" in text
    assert "- \\- con" in text and "- 1\\. số" in text


def test_new_things_are_marked_from_the_second_time(store):
    account = store.add("dummy")
    first = {"su_kien": [item()], "viec_can_lam": [{"viec": "làm SPI", "goc": "a"}]}
    ai_job.save_summary(store, account, "t", "AI giả", json.dumps(first), {})
    assert "**Mới**" not in store.summaries(account)[0].text
    second = {
        "su_kien": [item(), item(ngay="2027-01-20", viec="Phỏng vấn", loai="event")],
        "viec_can_lam": [{"viec": "Làm bài SPI", "goc": "a"}, {"viec": "gửi ảnh", "goc": "b"}],
    }
    ai_job.save_summary(store, account, "t", "AI giả", json.dumps(second), {})
    lines = [x for x in store.summaries(account)[0].text.split("\n") if "**Mới**" in x]
    assert len(lines) == 2 and "Phỏng vấn" in lines[0] and "gửi ảnh" in lines[1]


def test_known_things_are_told_to_the_ai(store):
    account = store.add("dummy")
    raw = {"su_kien": [item(ngay="2099-01-07")], "tin_moi": [{"y": "có video"}]}
    ai_job.save_summary(store, account, "t", "AI giả", json.dumps(raw), {})
    store.add_summary(account, "t", "AI giả", "bản cũ chỉ có chữ")
    known = ai_job.already_told(store, account)
    assert [e["viec"] for e in known["su_kien"]] == ["Nộp ES"] and known["tin"] == ["có video"]


def test_old_summaries_are_shown_as_they_were():
    old = store.Summary(1, "2026-12-01 09:00", "t", "AI giả", "## Tin mới\nx")
    assert digest.text_of(old, "ri") == "## Tin mới\nx"


def test_answer_with_a_quote_that_is_not_there():
    raw = json.dumps({"trich": [{"goc": "面談 1/14"}], "tra_loi": "**14/1**"})
    assert digest.answer_text(raw, {"t1": PAGE}) == "**14/1**"
    raw = json.dumps({"trich": [{"goc": "面談 1/15"}], "tra_loi": "15/1"})
    assert "「面談 1/15」" in digest.answer_text(raw, {"t1": PAGE})
    assert digest.answer_text("chữ thường", {}) == "chữ thường"


def test_page_ids_become_titles():
    pages = {"t1": "選考*案内\n本文", "t3": "マイページ\nx"}
    found = {"su_kien": [], "canh_bao": ["Thư t1 khác trang đầu (t3), xem t9 và at1"]}
    warned = digest.check(found, pages, TODAY)["canh_bao"]
    assert warned == ["Thư 「選考*案内」 khác trang đầu, xem t9 và at1"]
    assert digest.answer_text('{"tra_loi": "Theo t1"}', pages) == "Theo 「選考\\*案内」"


def test_two_courses_on_one_day_stay_apart(store):
    account = store.add("dummy")
    names = ["Khóa thiết kế", "Khóa thi công"]
    events = [store_event(name) for name in names]
    for _ in range(2):  # lần hai không được thêm gì
        store.add_events(account, [store_event(name) for name in names], find_moves=True)
        assert sorted(e.title for e in store.events()) == sorted(e.title for e in events)


def store_event(title: str) -> store.Event:
    return store.Event("event", "2099-02-22", "", title, "日程:2月22日 場所:本社ビル")


# --- gọi lệnh ---
class Recorder(ai.Runner):
    def __init__(self, answer: object):
        super().__init__()
        self.answer, self.command, self.stdin, self.schema = json.dumps(answer), [], "", ""

    def run(self, command, prompt, _cwd):
        self.command, self.stdin = command, prompt
        if "--json-schema" in command:
            self.schema = command[command.index("--json-schema") + 1]
        if "--system-prompt-file" in command:
            path = Path(command[command.index("--system-prompt-file") + 1])
            self.rules = path.read_text(encoding="utf-8")
        return self.answer


def test_claude_gets_rules_apart_from_web_text(monkeypatch):
    monkeypatch.setattr(ai, "_program", lambda name: name)
    built = prompt.build_summary("dummy", [Page("t", "", "本文")], [])
    runner = Recorder({"structured_output": {"su_kien": []}, "is_error": False})
    raw = ai.Claude().ask(built, runner)
    assert digest.read_summary(raw) == {"su_kien": []}
    assert runner.rules == built.rules
    assert runner.stdin == built.data and json.loads(runner.schema) == json.loads(built.schema)
    with pytest.raises(ai.Flaky):
        ai.Claude().ask(built, Recorder({"subtype": "error_max_turns", "result": None}))


@pytest.mark.parametrize(
    ("detail", "said"),
    [
        ("Quota exhausted for model", "Hết lượt dùng AI"),
        ("Error building toolbox: dummy", "agy không nạp được một MCP"),
        ("Not logged in", "AI chưa đăng nhập"),
        ("lạ", ""),
    ],
)
def test_errors_are_explained(detail, said):
    text = ai._explain(detail)
    assert text.startswith(said) and (detail in text or not said)
