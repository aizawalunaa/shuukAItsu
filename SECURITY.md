# Security

shuukAItsu handles passwords and private mail, so security reports come first.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private form instead: [report a vulnerability](https://github.com/aizawalunaa/shuukAItsu/security/advisories/new). Only you and the maintainer can read it.

Helpful things to include:

- what an attacker could do, and what they would need first
- steps to reproduce, using a made-up page and made-up values
- the app version and the Windows version

Leave out real login IDs, passwords, cookies, mail and company data, even in a private report.

This is a one-person project, so there is no guaranteed response time and no bounty. Only the latest release gets fixes.

## What counts

- a password, API key or cookie ending up anywhere except Windows Credential Manager or that company's browser profile
- a password filled in on the wrong site
- the app pressing a button it should leave to you (提出, 予約, 辞退 and the like)
- login IDs, passwords or Profile details reaching the AI even though the filter should have caught them
- a mypage, a message or an AI answer that can run code in the app or read another company's data

The filter in front of the AI has known limits, for example a password written in the middle of a sentence with no label. Found a common case it misses? That is worth a report too.

## 日本語

脆弱性を見つけたら、公開のissueには書かず、上のリンクの非公開フォームから知らせてください。本物のID、パスワード、メッセージ、企業の情報は書かないでください。

## Tiếng Việt

Tìm ra lỗ hổng thì đừng mở issue công khai, hãy dùng biểu mẫu kín ở link trên. Đừng kèm ID, mật khẩu, thư hay dữ liệu công ty thật.
