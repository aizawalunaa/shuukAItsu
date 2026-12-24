"""Test hook pre-commit.

Chuỗi giống bí mật chỉ được ghép lúc chạy (<S> thay bằng FAKE), để chính file này commit được.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "check_staged.py"
spec = importlib.util.spec_from_file_location("check_staged", SCRIPT)
check_staged = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_staged)

FAKE = "Tr0ub4dor" + "Horse"


@pytest.mark.parametrize(
    "path",
    [
        "accounts.xlsx",
        "sub/Danh sách.XLSX",
        "export.csv",
        "data/app.txt",
        "data/profiles/sample/Cookies",
        "app.log",
        ".env",
        ".env.local",
        "shuukatsu.sqlite3",
    ],
)
def test_blocked_paths(path):
    assert check_staged.check_path(path)


@pytest.mark.parametrize(
    "path", ["src/shuukatsu/data.py", ".env.example", "docs/portable.md", "tests/fixtures/a.html"]
)
def test_allowed_paths(path):
    assert check_staged.check_path(path) is None


@pytest.mark.parametrize(
    "line",
    [
        'password = "<S>"',
        "DB_PASSWORD=<S>",
        '"password": "<S>",',
        'password: str = "<S>"',
        "パスワード：<S>",
        "mật khẩu: <S>",
        "api_key = '<S>'",
        '<input type="password" name="pw" value="<S>">',
        '<input type="hidden" name="csrf_token" value="<S>">',
        "gh" + "p_" + "a1B2" * 9,
        "sk-" + "ant-" + "a1B2c3" * 5,
        "AI" + "za" + "a1B2c" * 7,
        "-----BEGIN RSA " + "PRIVATE KEY-----",
        "Set-" + "Cookie: JSESSIONID=" + "0A1B2C3D4E5F",
    ],
)
def test_secret_lines_are_blocked(line):
    assert check_staged.check_line(line.replace("<S>", FAKE))


@pytest.mark.parametrize(
    "line",
    [
        "password = keyring.get_password(SERVICE, account_id)",
        "token = sha256(data)",
        'password_selector = "input[type=password]"',
        '<input type="password" name="f2">',
        '<label for="f2">パスワード</label>',
        'password = "dummy-password-1"',
        "mật khẩu: chỉ nằm trong Windows Credential Manager",
        'if password == "":',
        '{ url = "https://files.pythonhosted.org/x.whl", hash = "sha256:0a1b2c3d4e5f" }',
    ],
)
def test_normal_lines_pass(line):
    assert check_staged.check_line(line) is None


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q"], check=True)
    return tmp_path


def run_hook() -> subprocess.CompletedProcess[bytes]:
    subprocess.run(["git", "add", "-A", "-f"], check=True, capture_output=True)
    return subprocess.run([sys.executable, str(SCRIPT)], capture_output=True)


def test_hook_blocks_and_never_prints_the_secret(repo):
    code = 'x = 1\npassword = "<S>"\n'.replace("<S>", FAKE)
    (repo / "設定 file.py").write_text(code, encoding="utf-8")
    (repo / "accounts.xlsx").write_bytes(b"PK")
    result = run_hook()
    stderr = result.stderr.decode("utf-8")
    assert result.returncode == 1
    assert "設定 file.py:2" in stderr
    assert "accounts.xlsx" in stderr
    assert FAKE not in stderr + result.stdout.decode("utf-8")


def test_only_the_known_labels_of_the_locale_files_pass(repo):
    folder = repo / "src" / "shuukatsu" / "locale"
    folder.mkdir(parents=True)
    known = [(p, k, v) for p, k, v in sorted(check_staged.KNOWN_LABELS)]
    for name in ("en.json", "ja.json"):
        lines = [f' "{k}": "{v}"' for p, k, v in known if p.endswith(name)]
        (folder / name).write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    assert run_hook().returncode == 0
    path, key, label = known[0]
    # Đổi giá trị, hoặc cùng dòng đó ở file khác, thì vẫn chặn
    (folder / "en.json").write_text(f' "{key}": "{FAKE}"\n', encoding="utf-8")
    assert run_hook().returncode == 1
    assert not check_staged.is_known_label("notes.json", f'"{key}": "{label}"')
    assert check_staged.is_known_label(path, f'"{key}": "{label}"')


def test_hook_passes_clean_commit(repo):
    (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
    assert run_hook().returncode == 0
