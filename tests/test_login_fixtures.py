"""Kiểm tra fixture HTML: đúng tình huống cần giả lập, và không chứa thông tin cá nhân."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
ALL_FIXTURES = sorted(FIXTURES.rglob("*.html"))

EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
PHONE = re.compile(r"(?<!\d)0\d{1,4}-\d{1,4}-\d{3,4}(?!\d)")


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: v or "" for k, v in attrs}))


def tags_of(path: Path) -> list[tuple[str, dict[str, str]]]:
    parser = _Tags()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser.tags


def inputs(path: Path, type_: str) -> list[dict[str, str]]:
    return [a for t, a in tags_of(path) if t == "input" and a.get("type", "text") == type_]


@pytest.mark.parametrize("path", ALL_FIXTURES, ids=lambda p: p.stem)
def test_fixture_has_no_personal_data(path):
    text = path.read_text(encoding="utf-8")
    domains = [m.group(1) for m in EMAIL.finditer(text)]
    assert all(d.startswith("example.") for d in domains), "chỉ dùng email @example.*"
    assert not PHONE.search(text), "có chuỗi giống số điện thoại"
    for attrs in inputs(path, "password") + inputs(path, "text"):
        assert not attrs.get("value"), "ô ID/mật khẩu phải để trống"
    for attrs in inputs(path, "hidden"):
        value = attrs.get("value", "")
        assert not value or "dummy" in value, "giá trị ô hidden (token, session) phải là dummy"


@pytest.mark.parametrize(
    "name",
    ["basic", "with_other_buttons", "failed", "captcha", "axol", "axol_failed", "iweb", "snar"],
)
def test_login_pages_have_one_password_box_and_one_login_button(name):
    path = FIXTURES / "login" / f"{name}.html"
    assert len(inputs(path, "password")) == 1
    assert len([a for _, a in tags_of(path) if a.get("data-test") == "login"]) == 1


@pytest.mark.parametrize("name", ["one_time_code", "home_after_login"])
def test_other_pages_have_no_password_box(name):
    path = FIXTURES / "login" / f"{name}.html"
    assert inputs(path, "password") == []
    assert not any(a.get("data-test") == "login" for _, a in tags_of(path))
