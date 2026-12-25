"""Bản báo lỗi để người dùng tự gửi lên GitHub Issue. Module này chỉ soạn chữ, không gửi gì.

Bản tóm tắt chỉ lấy từ `diagnostics`, nên chỉ có các trường được phép ghi. Viết bằng tiếng Anh vì
issue là công khai. Người dùng xem và sửa trước, app mở đúng những gì họ đã duyệt.
"""

from collections.abc import Iterator
from urllib.parse import quote, urlencode

from . import diagnostics
from .diagnostics import Event, span

NEW_ISSUE = "https://github.com/aizawalunaa/shuukAItsu/issues/new"
TEMPLATE = "bug_report.yml"
FIELD = "diagnostics"  # id của ô trong mẫu issue. Mẫu dạng form nhận theo id, không nhận `body`
DAYS = 7
MAX_PROBLEMS = 10
MAX_BODY = 6000  # ký tự
MAX_TITLE = 200
MAX_URL = 7800  # GitHub trả lỗi 414 khi địa chỉ dài hơn khoảng 8 KB
AT = "    at "  # đầu dòng của stack trace, để biết dòng nào bớt được trước
CUT = "\n[shortened]"


def _what(event: Event) -> str:
    where = [part.value for part in (event.system, event.step) if part]
    return " / ".join([*where, event.code.value])


def _problem(event: Event, versions: dict[str, str]) -> Iterator[str]:
    yield f"- {event.day} {event.kind.value}: {_what(event)}"
    yield f"  in {event.module}.{event.function}, retries {event.retries}"
    if event.error:
        yield f"  exception {event.error}"
    for module, line, function in reversed(event.stack):  # chỗ lỗi xảy ra đứng đầu
        yield f"{AT}{module}:{line} {function}"
    then = {name: getattr(event, name) for name in versions}
    if then != versions:
        yield "  on " + _versions(then)


def _versions(numbers: dict[str, str]) -> str:
    return ", ".join(f"{name} {number or '?'}" for name, number in numbers.items())


def _problems() -> list[Event]:
    """Mới nhất trước. Cùng một lỗi ở nhiều ngày thì chỉ lấy lần cuối."""
    found: dict[tuple, Event] = {}
    for event in diagnostics.events(DAYS):
        found.setdefault((event.code, event.system, event.step, event.error, event.stack), event)
    return list(found.values())[:MAX_PROBLEMS]


def build() -> tuple[str, str]:
    """Tiêu đề và nội dung điền sẵn, cho người dùng sửa."""
    versions, problems = diagnostics.versions(), _problems()
    lines = [_versions(versions), "", f"Problems in the last {DAYS} days, newest first:"]
    for event in problems:
        lines += _problem(event, versions)
    if not problems:
        lines.append("- none recorded")
    lines += ["", f"Runs in the last {DAYS} days, counts are ranges:"]
    totals = diagnostics.totals(DAYS)
    for (system, step), tally in sorted(totals.items()):
        text = f"- {system.value} / {step.value}: runs {span(tally.runs)}"
        text += f", ok {span(tally.ok)}, failed {span(tally.failed)}"
        if tally.timed:
            text += f", average {tally.average:.1f}s, longest {tally.longest:.1f}s"
        lines.append(text)
    if not totals:
        lines.append("- none recorded")
    title = f"Bug: {_what(problems[0])}" if problems else "Bug: "
    return title, "\n".join(lines)


def _url(title: str, body: str) -> str:
    asked = {"template": TEMPLATE, "title": title, FIELD: body}
    return f"{NEW_ISSUE}?{urlencode(asked, quote_via=quote, safe='')}"


def issue_url(title: str, body: str) -> tuple[str, bool]:
    """Địa chỉ trang tạo issue đã điền sẵn, và có phải bớt nội dung cho vừa không."""
    title = " ".join(title.split())[:MAX_TITLE]

    def fits(text: str) -> bool:
        return len(text) <= MAX_BODY and len(_url(title, text)) <= MAX_URL

    if fits(body):
        return _url(title, body), False
    lines = body.splitlines()
    # Bớt stack trace trước, từ cuối bản báo lỗi, tức là từ lỗi cũ nhất và chỗ xa lỗi nhất
    for index in reversed(range(len(lines))):
        if lines[index].startswith(AT):
            del lines[index]
            if fits("\n".join(lines) + CUT):
                return _url(title, "\n".join(lines) + CUT), True
    text = "\n".join(lines)
    low, high = 0, len(text)  # vẫn quá dài: cắt phần cuối
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if fits(text[:middle] + CUT) else (low, middle - 1)
    return _url(title, text[:low] + CUT), True
