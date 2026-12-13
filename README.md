# tg-cli

A small command-line client for your own Telegram account, built on [Telethon](https://github.com/LonamiWebs/Telethon).
Made for channel admins who want to read chats, post, and manage scheduled posts from the terminal or from scripts (including AI coding agents).

## Setup

```bash
pip install -r requirements.txt
cp config.example.json config.json   # put your api_id / api_hash from https://my.telegram.org
python3 tg.py send-code +15551234567
python3 tg.py sign-in 12345 [2fa-password]
```

Or log in by QR code: `python3 tg.py qr-login` (writes `qr.png`, scan it in Telegram → Settings → Devices).

## Commands

```bash
python3 tg.py chats [-n 30]                 # recent chats with unread counts
python3 tg.py unread [-n 10] [--all]        # unread messages (--all includes channels)
python3 tg.py read "Alice" [-n 20]          # last messages in a chat
python3 tg.py send "Alice" "hello"          # send a message
python3 tg.py send-file "Alice" file.mp3 ["caption"]
python3 tg.py scheduled "My Channel" [--text]   # list scheduled posts
python3 tg.py schedule "My Channel" "2026-10-15 18:00" "text or @post.txt" [--file img.jpg]
```

Chats are matched by name or @username (exact match first, then partial).
Scheduling uses your system time zone, or set `TG_TZ=Europe/Berlin`.

## Security

`tg_session.txt` gives full access to your account. It is in `.gitignore` — never commit or share it.

## License

MIT
