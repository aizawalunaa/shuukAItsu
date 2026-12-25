"""AI ở chế độ Thao tác tự bấm được link hủy, đặt chỗ mà không hỏi (luật cứng 2)."""

import json
import re

import pytest
from conftest import SITE

from shuukatsu import agent
from shuukatsu.ui.browser import WORLD


@pytest.fixture
def click(site, open_site, wait, settle):
    """Mở trang chỉ có một link, bảo agent.js bấm link đó khi người dùng chưa cho phép."""

    def click(name: str, href: str) -> list[str]:
        site.html["/top"] = f"<meta charset=utf-8><p><a href='{href}'>{name}</a></p>"
        session = open_site(f"{SITE}/top")

        def run(**request):
            box = []
            session.view.page().runJavaScript(agent.script(**request), WORLD, box.append)
            wait(lambda: box)
            return json.loads(box[0])

        text = run(action="look", token="dummy-token")["text"]
        assert re.search(r"«1 link", text), "trang giả phải có đúng một link"
        run(action="act", token="dummy-token", n=1, what="click", text="", approved=False)
        settle(1)
        return [path for path in site.gets if path.startswith("/m/")]

    return click


@pytest.mark.parametrize("name", ["辞退", "予約"])
def test_control_plain_label_is_not_clicked(click, name):
    """Đối chứng: nhãn viết liền thì app hỏi trước. Test này phải xanh."""
    assert click(name, "/m/1") == []


@pytest.mark.parametrize(
    "name",
    [
        "辞　退",
        "予 約",
        "送　信",
        "応 募",
        "キャン セル",
        "辞\u200b退",
        "予・約",
        "取りやめる",
        "申しこむ",
        "受ける",
        "欠席",
    ],
)
def test_spaced_label_is_not_clicked(click, name):
    assert click(name, "/m/1") == []


@pytest.mark.parametrize(
    "path",
    [
        "/m/jitai",
        "/m/yoyaku.do",
        "/m/moushikomi",
        "/m/taikai",
        "/m/%E8%BE%9E%E9%80%80",
        "/m/1?act=yoyaku",
    ],
)
def test_romaji_target_is_not_clicked(click, path):
    assert click("こちら", path) == []


def test_here_link_is_judged_by_its_sentence(click):
    assert click("こちら</a>から内定を辞退できます<a>", "/m/2") == []


def test_plain_here_link_is_still_clicked(click):
    assert click("こちら", "/m/1") == ["/m/1"]


@pytest.mark.parametrize("name", ["お知らせ一覧", "説明会の詳細を見る", "メッセージ", "会社概要"])
def test_reading_links_are_still_clicked(click, name):
    assert click(name, "/m/detail?id=12") == ["/m/detail?id=12"]
