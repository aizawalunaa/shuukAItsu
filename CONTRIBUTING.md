# Contributing to shuukAItsu

Thanks for looking under the hood. Issues and pull requests are welcome in English, 日本語 or Tiếng Việt. Most code comments and the documents in `docs/` are in Vietnamese.

## Set up

You need Windows, [uv](https://docs.astral.sh/uv/) and Git for Windows.

```powershell
git clone https://github.com/aizawalunaa/shuukAItsu.git
cd shuukAItsu
uv sync
git config core.hooksPath .githooks
```

The last line turns on a hook that blocks commits with spreadsheets, databases, logs or anything that looks like a password. Git does not turn hooks on by itself, so run it in every clone.

If you cloned to a folder outside `C:\Users`, also run `uv run python scripts/protect_folder.py` once. Windows lets every account on the PC edit files there, and one test fails until that is closed.

| Task | Command |
|---|---|
| Run the app | `uv run shuukatsu` |
| Run the tests | `uv run pytest -n 8` |
| Lint | `uv run ruff check` |
| Format | `uv run ruff format` |
| Build the zip | `uv run --group build python scripts/build.py` |
| Retake the README screenshots | `uv run --with psutil python scripts/shoot_readme.py` |
| Redraw the banner | `uv run python scripts/draw_banner.py` |

To try the app without touching your own data, point `SHUUKATSU_DATA` at an empty folder first:

```powershell
$env:SHUUKATSU_DATA = "$env:TEMP\shuukatsu-test"
```

## House rules

1. **No real data.** No login IDs, mail, company names or saved pages from a real mypage in code, tests, issues or screenshots. Fake secrets in tests must contain the word `dummy`.
2. **Passwords stay in Windows Credential Manager.** Never in a file, a log or an error message.
3. **The app presses very little.** The login button, the inbox link and message titles, and マイページへ on SNAR. Everything else belongs to the user. Please open an issue before changing that list.
4. **Logging goes through `diagnostics.py`,** which accepts fixed codes only. A new field means updating [docs/PRIVACY.md](docs/PRIVACY.md) too.
5. **Text on screen goes through `t("...")`,** with translations in `src/shuukatsu/locale/en.json` and `ja.json`. Fixes from native speakers are very welcome.
6. **Don't test logins against real sites.** Use pages in `tests/fixtures/`.

## Adding a mypage system

An adapter only describes what the login page looks like: which address, which fields, which button. Adapters live in [src/shuukatsu/adapters/\_\_init\_\_.py](src/shuukatsu/adapters/__init__.py), and the current list and the steps are in [docs/ADAPTERS.md](docs/ADAPTERS.md) (Vietnamese).

Not a programmer? Open an issue with the address of the login page, without anything after a `?`. That is often enough to start.

## Pull requests

Keep them small, say what changed for the user, and make sure tests and lint pass. For a larger idea, open an issue first so nobody writes the same thing twice.

Security problems go to [SECURITY.md](SECURITY.md), not to an issue.
