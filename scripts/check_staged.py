"""Hook pre-commit: chặn commit nếu phần đã stage chứa dữ liệu cá nhân, mật khẩu hoặc token.

Chỉ in tên file, số dòng và loại vi phạm. Không bao giờ in nội dung dòng bị chặn.
Giá trị giả trong test/fixture phải chứa chữ "dummy" để được bỏ qua.
"""

import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import PurePosixPath

BLOCKED_SUFFIXES = {
    ".xlsx",
    ".xls",
    ".xlsm",
    ".csv",
    ".log",
    ".db",
    ".sqlite",
    ".sqlite3",
}

_KEY = (
    r"[\w-]*(?:password|passwd|passphrase|pwd|secret|token|api[_-]?key"
    r"|パスワード|暗証番号|mật khẩu)"
)
# key = "giá trị", "key": "giá trị", key: str = "giá trị"
_QUOTED = re.compile(
    _KEY + r"[\"']?\s*(?::\s*\w+\s*)?[=:：]\s*[rbf]?(?:\"([^\"]{4,})\"|'([^']{4,})')", re.I
)
# key=giatri123 (không ngoặc): chỉ tính khi có cả chữ lẫn số, để không bắt nhầm lời gọi hàm
_BARE = re.compile(
    _KEY + r"[\"']?\s*[=:：]\s*(?=[^\s]*\d)(?=[^\s]*[A-Za-z])"
    r"([^\s\"'(){}\[\]<>,;]{6,})(?![\w(\[.])",
    re.I,
)
_INPUT_TAG = re.compile(r"<input\b[^>]*>", re.I)
_INPUT_SENSITIVE = re.compile(
    r"\b(?:type|name|id)\s*=\s*[\"']?[\w-]*(?:password|passwd|pwd|token|csrf|session)", re.I
)
_INPUT_VALUE = re.compile(r"\bvalue\s*=\s*[\"']([^\"']+)[\"']", re.I)

TOKEN_PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "token AWS": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "token GitHub": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,})"),
    "API key Anthropic/OpenAI": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "API key Google": re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    "token Slack": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "JWT": re.compile(r"\beyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]+"),
    "header Authorization": re.compile(r"\bbearer\s+[A-Za-z0-9._~+/-]{20,}", re.I),
    "cookie": re.compile(r"\b(?:set-)?cookie\s*:\s*[^\s=;]+=[^\s;]{8,}", re.I),
}

# Nhãn trên giao diện, không phải mật khẩu. Phải trùng cả file, câu gốc và bản dịch
_LOCALE = "src/shuukatsu/locale/"
KNOWN_LABELS = {
    (_LOCALE + "en.json", "Mật khẩu", "Password"),
    (_LOCALE + "en.json", "Sửa ID, mật khẩu", "Edit ID and password"),
    (_LOCALE + "ja.json", "Mật khẩu", "パスワード"),
    (_LOCALE + "ja.json", "Sửa ID, mật khẩu", "ID・パスワードを編集"),
}


def is_known_label(path: str, line: str) -> bool:
    pair = re.fullmatch(r'\s*"([^"]*)": "([^"]*)",?\s*', line)
    return pair is not None and (path, *pair.groups()) in KNOWN_LABELS


def is_placeholder(value: str) -> bool:
    return (
        "dummy" in value.lower()
        or not value.strip("*xX.… ")
        or re.fullmatch(r"<[^<>]*>", value) is not None
    )


def check_path(path: str) -> str | None:
    """Trả về lý do nếu file này không được commit."""
    p = PurePosixPath(path.lower())
    if "data" in p.parts[:-1]:
        return "nằm trong thư mục data/"
    if p.suffix in BLOCKED_SUFFIXES:
        return f"file {p.suffix} có thể chứa dữ liệu cá nhân"
    if (p.name == ".env" or p.name.startswith(".env.")) and p.name != ".env.example":
        return "file .env"
    return None


def check_line(line: str) -> str | None:
    """Trả về loại vi phạm nếu dòng giống như chứa mật khẩu hoặc token."""
    for name, pattern in TOKEN_PATTERNS.items():
        match = pattern.search(line)
        if match and not is_placeholder(match.group()):
            return f"giống {name}"
    for match in _QUOTED.finditer(line):
        if not is_placeholder(match.group(1) or match.group(2)):
            return "giống mật khẩu hoặc token được gán giá trị"
    for match in _BARE.finditer(line):
        if not is_placeholder(match.group(1)):
            return "giống mật khẩu hoặc token được gán giá trị"
    for tag in _INPUT_TAG.findall(line):
        value = _INPUT_VALUE.search(tag)
        if value and _INPUT_SENSITIVE.search(tag) and not is_placeholder(value.group(1)):
            return "ô mật khẩu/token trong HTML còn giá trị thật"
    return None


def _git(*args: str) -> str:
    result = subprocess.run(["git", "-c", "core.quotepath=off", *args], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", "replace"))
    return result.stdout.decode("utf-8", "replace")


def staged_files() -> list[str]:
    out = _git("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=d", "-z")
    return [name for name in out.split("\0") if name]


def added_lines(path: str) -> Iterator[tuple[int, str]]:
    """Các dòng được thêm trong file đã stage, kèm số dòng ở bản mới."""
    diff = _git(
        "diff", "--cached", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv",
        "-U0", "--", f":(top,literal){path}",
    )  # fmt: skip
    line_no, in_hunk = 0, False
    for line in diff.split("\n"):
        if hunk := re.match(r"@@ -\S+ \+(\d+)", line):
            line_no, in_hunk = int(hunk.group(1)), True
        elif in_hunk and line.startswith("+"):
            yield line_no, line[1:]
            line_no += 1


def find_problems() -> list[str]:
    problems = []
    for path in staged_files():
        if reason := check_path(path):
            problems.append(f"{path}: {reason}")
            continue
        for line_no, line in added_lines(path):
            if is_known_label(path, line):
                continue
            if reason := check_line(line):
                problems.append(f"{path}:{line_no}: {reason}")
    return problems


def main() -> int:
    # Máy dùng codepage 932: ép UTF-8 để in được tiếng Việt và tên file tiếng Nhật.
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    problems = find_problems()
    if not problems:
        return 0
    print("COMMIT BỊ CHẶN, có thể lộ dữ liệu cá nhân:", file=sys.stderr)
    for problem in problems:
        print(f"  - {problem}", file=sys.stderr)
    print(
        "Bỏ file khỏi commit: git restore --staged <file>\n"
        'Nếu là giá trị giả cho test, đặt chữ "dummy" trong giá trị đó.',
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
