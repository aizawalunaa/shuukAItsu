English · [日本語](README.ja.md) · [Tiếng Việt](README.vi.md)

# shuukAItsu

**Every 就活 mypage in one window. Every deadline on one page.**

[Download](https://github.com/aizawalunaa/shuukAItsu/releases/latest) · [Features](#features) · [Install](#install) · [Report a bug](https://github.com/aizawalunaa/shuukAItsu/issues/new/choose)

![shuukAItsu: a list of companies on the left, a six-week timeline of deadlines and interviews on the right](docs/assets/banner.png)

Job hunting in Japan means one mypage per company: another ID, another password, another inbox where a deadline can hide. shuukAItsu is a Windows app that keeps them all side by side, signs you in, and has an AI read the Japanese, so you know what is due and when.

It speaks English, Japanese and Vietnamese. It does the reading. You do the applying.

> A personal project with no warranty, not affiliated with any company or mypage provider. The app signs in to your accounts for you, so read each site's terms first. Dates read by an AI can be wrong: check the mypage before you rely on one.

## Features

- **One click, signed in.** Pick a company and its real mypage opens inside the app, with your ID and password filled in and the login button pressed. Every company keeps its own cookies, so sessions never mix.
- **Update all.** One button visits your companies, reads the top page and up to 10 new messages each, and asks the AI for a summary only where something changed.
- **Dates that get checked.** Every date the AI finds is compared with the original Japanese sentence. If they don't match, the app says "Unsure" instead of pretending.
- **A dashboard for the season.** Six weeks on one timeline, filtered by 文系 or 理系, internship, 選考 or 説明会. Send an event to Google Calendar, or export them all as `.ics`.
- **Ask the page.** "What should I do first?" works on the open mypage, on one company, or on all of them. In Act mode the AI can open links and fill in fields for you.
- **ES library.** Keep your 志望動機 and ガクチカ in one place with a character counter. The AI can suggest edits, shorten to fit or write a first draft.
- **Registration without the retyping.** Paste a pre-entry link and the app fills the form from your Profile. Green outline: done. Orange outline: yours.
- **Hands off the big buttons.** 提出, 予約 and 辞退 are never pressed behind your back. In Act mode the app stops and waits until you press Allow.

## Screenshots

Every company, message and person below is made up.

| ![Upcoming events](docs/assets/screenshots/en/events.png) | ![Dashboard](docs/assets/screenshots/en/dashboard.png) | ![Company](docs/assets/screenshots/en/company.png) |
|---|---|---|
| **Upcoming events**<br>What needs you now, on top. | **Dashboard**<br>Six weeks at a glance. | **Company**<br>Stage, dates, AI summary. |
| ![Mypage and AI](docs/assets/screenshots/en/mypage.png) | ![Inbox](docs/assets/screenshots/en/mail.png) | ![New registration](docs/assets/screenshots/en/register.png) |
| **Mypage and AI**<br>The real page, plus answers. | **Inbox**<br>Company mail, already signed in. | **New registration**<br>The form, already filled in. |
| ![ES library](docs/assets/screenshots/en/es.png) | ![Settings](docs/assets/screenshots/en/settings.png) | ![Dark mode](docs/assets/screenshots/en/dark.png) |
| **ES library**<br>Write once, reuse often. | **Settings**<br>Your language, your AI. | **Dark mode**<br>For deadlines at 23:59. |

## How it works

1. **Add your companies.** Type them in, import an Excel list, or paste a link under New registration.
2. **Click a company.** The app fills in the login form and signs you in. At a CAPTCHA, a one-time code or a failed login it stops and hands over to you. After two failures it stops trying.
3. **Press Update all.** It opens at most two companies at a time, and clicks only the login button, the inbox link and message titles. Messages it opens become read on the mypage.
4. **Read the summary.** News, deadlines and to-dos in your language, with the original Japanese next to each date.
5. **Apply.** That part is still you.

Nothing runs in the background or on a schedule. Close the window and it is closed. Every button and shortcut is described in [the guide](docs/guide.vi.md) (in Vietnamese).

## Supported mypages

The app runs smoothest on **AXOL** and **i-web**. SNAR works too, but still has rough edges.

| System | Address looks like | What you get |
|---|---|---|
| AXOL | `axol.jp` | Automatic login. The first time you press 規約に同意してログイン yourself, after that the app does it. |
| i-web | `mypage.*.i-webs.jp`, `*.i-web.jpn.com` | Automatic login |
| SNAR (sonar) | `*.snar.jp` | Automatic login, then straight on to マイページ. Not fully smooth yet. |
| Everything else | any `https://` site | A general adapter looks for the ID and password fields. If it can't find them, you sign in by hand and the rest still works. |

Adapters of their own for MIWS, e2r and the マイナビ and リクナビ systems: coming soon, once someone can share a login page address. The list lives in [docs/ADAPTERS.md](docs/ADAPTERS.md).

## In development

- **ES with AI, start to finish.** Drafting, writing and editing your ES, then filling it in on the mypage form. The ES library already suggests edits and first drafts; the rest is on the way.

## Install

You need Windows 11, or Windows 10 version 1809 or later (64-bit, x64).

| | Download | From source |
|---|---|---|
| For | Using it | Changing it |
| Needs | Nothing else | [uv](https://docs.astral.sh/uv/) |
| Start with | `shuukatsu.exe` | `shuukatsu.bat` |

### Download

1. Get the `win64.zip` file from the [latest release](https://github.com/aizawalunaa/shuukAItsu/releases/latest).
2. Unzip the whole folder. `shuukatsu.exe` needs the `_internal` folder next to it.
3. Run `shuukatsu.exe`.

The app is not code-signed, so Windows SmartScreen may warn you. If the file came from the release page above, choose **More info**, then **Run anyway**.

### From source

1. Install uv once: `winget install --id=astral-sh.uv -e`
2. Press **Code > Download ZIP** at the top of this page and unzip it, or use `git clone`.
3. Double-click `shuukatsu.bat`. The first start downloads Python 3.13 and the libraries, so it takes a few minutes.

Prefer the command line?

```powershell
git clone https://github.com/aizawalunaa/shuukAItsu.git
cd shuukAItsu
uv sync
uv run shuukatsu
```

### Import from Excel (optional)

Handy when you already keep a list. Make an `.xlsx` or `.xlsm` file: the first row of the **first sheet** holds the column titles, every row after it is one company.

| Company | URL | Login ID | Password |
|---|---|---|---|
| 株式会社サンプル | https://mypage.example.jp/login | dummy-id-01 | dummy-pass-01 |
| サンプル商事 | https://recruit.example.co.jp/ | dummy-id-02 | dummy-pass-02 |

- **Columns:** any order, extra ones are fine. Only the company name is required. Titles in English, Japanese or Vietnamese are recognised (`会社名`, `マイページURL`, `ログインID`, `パスワード`), and you confirm the columns before anything is imported.
- **IDs and passwords that start with 0:** format the column as **Text** before typing, or Excel drops the zero.
- **No formulas:** the app reads the formula, not its result.
- **One name per company:** a name the app already knows is updated, and empty cells keep the old value.

A password in a spreadsheet can be read by anyone who opens the file. The app copies it to Windows Credential Manager and leaves the file alone, so **delete that column, or the whole file, once the import is done**. You can also leave the column out and type passwords in the app.

### Pick an AI (optional)

Without one, login, the calendar and the ES library still work. You only miss the summaries, the chat and the writing help. Choose in Settings:

| AI | What it needs |
|---|---|
| Gemini (default) | The `agy` command, signed in |
| Claude | The `claude` command, signed in |
| ChatGPT | The `codex` command, signed in |
| API key | A key from OpenAI, Gemini, DeepSeek or OpenRouter, or any OpenAI-compatible address, including Ollama and LM Studio on your own PC |

## Privacy & security

- **Passwords** and API keys live in Windows Credential Manager and nowhere else. Not in the database, not in a log, not in a backup.
- **Your data** stays in the `.shuukatsu` folder of your Windows account. There is no server and no shuukAItsu account.
- **What the AI gets** is the text you ask about: pages, messages, your ES answers. Login IDs, passwords, codes in links and Profile details such as name, email, phone and address are masked first. Company names and the rest of the text are sent, and no filter is perfect.
- **Diagnostics** are off by default. Turned on, they stay on your computer. A bug report is posted only when you submit it.

What is and isn't recorded, line by line: [docs/PRIVACY.md](docs/PRIVACY.md#english). Found a hole? [SECURITY.md](SECURITY.md) says how to tell us quietly.

## Contributing

A new mypage system, a clearer translation, a bug with steps to reproduce: all welcome. Never paste real IDs, mail or company data into an issue. Setup and house rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Built with

[Python](https://www.python.org/) · [PySide6 and Qt WebEngine](https://doc.qt.io/qtforpython-6/) · [keyring](https://github.com/jaraco/keyring) · [openpyxl](https://openpyxl.readthedocs.io/) · [SQLite](https://www.sqlite.org/) · [uv](https://docs.astral.sh/uv/) · [PyInstaller](https://pyinstaller.org/)

## License

[MIT](LICENSE). The packaged download also contains Qt and PySide6 (LGPL-3.0) and other libraries under their own licenses.
