#!/usr/bin/env python3
"""Telegram from the command line (your own account, via Telethon).

  python3 tg.py send-code +15551234567     # step 1 of login: Telegram sends you a code
  python3 tg.py sign-in 12345 [password]   # step 2: the code (and 2FA password, if set)
  python3 tg.py chats [-n 30]              # recent chats with unread counts
  python3 tg.py unread [-n 10] [--all]     # unread in chats/groups (--all adds channels)
  python3 tg.py read "Alice" [-n 20]       # last messages in a chat
  python3 tg.py send "Alice" "hello"       # send a message
  python3 tg.py send-file "Alice" file.mp3 ["caption"]  # send a file
  python3 tg.py scheduled "My Channel"    # list scheduled posts
  python3 tg.py schedule "My Channel" "2026-10-15 18:00" "text" [--file f.jpg]  # schedule a post (local time, or TG_TZ)

Needs config.json next to this file: {"api_id": 123, "api_hash": "..."}
(from https://my.telegram.org -> API development tools).
tg_session.txt = full access to the account. Never share it.
"""
import argparse, asyncio, json, os, sys
from pathlib import Path

try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.errors import SessionPasswordNeededError
except ImportError:
    sys.exit("telethon not installed: python3 -m pip install telethon")

HERE = Path(__file__).resolve().parent
CFG = HERE / "config.json"
SESSION = HERE / "tg_session.txt"
PENDING = HERE / ".pending_login.json"

# Time zone for scheduling: TG_TZ env var (e.g. "Europe/Berlin"), else system local time.
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo(os.environ["TG_TZ"]) if os.environ.get("TG_TZ") else None
except Exception:
    TZ = None


def client():
    if not CFG.exists():
        sys.exit(f"missing {CFG} with api_id and api_hash")
    c = json.loads(CFG.read_text())
    s = SESSION.read_text().strip() if SESSION.exists() else ""
    return TelegramClient(StringSession(s), int(c["api_id"]), c["api_hash"])


def save(c):
    SESSION.write_text(c.session.save())
    os.chmod(SESSION, 0o600)


def who(m):
    s = m.sender
    if s is None:
        return "?"
    if getattr(s, "first_name", None) or getattr(s, "last_name", None):
        return " ".join(x for x in (s.first_name, s.last_name) if x)
    return getattr(s, "title", None) or getattr(s, "username", None) or str(s.id)


def fmt(m, me_id):
    t = m.date.astimezone().strftime("%d.%m %H:%M")
    name = "me" if m.sender_id == me_id else who(m)
    body = m.message or ""
    if m.media and not body:
        body = f"[{type(m.media).__name__.replace('MessageMedia', '').lower()}]"
    elif m.media:
        body = f"[{type(m.media).__name__.replace('MessageMedia', '').lower()}] {body}"
    body = body.replace("\n", " ")
    if len(body) > 300:
        body = body[:300] + "…"
    return f"{t}  {name}: {body}"


async def find_chat(c, query):
    q = query.lower().lstrip("@")
    exact, partial = [], []
    async for d in c.iter_dialogs():
        names = [d.name or ""]
        u = getattr(d.entity, "username", None)
        if u:
            names.append(u)
        low = [n.lower() for n in names]
        if q in low:
            exact.append(d)
        elif any(q in n for n in low):
            partial.append(d)
    hits = exact or partial
    if len(hits) == 1:
        return hits[0]
    if not hits:
        sys.exit(f"no chat matches '{query}'")
    print(f"'{query}' matches several chats, be more specific:")
    for d in hits[:15]:
        print(f"  {d.name}  (id {d.id})")
    sys.exit(1)


async def main(a):
    c = client()
    await c.connect()
    try:
        if a.cmd == "send-code":
            r = await c.send_code_request(a.phone)
            PENDING.write_text(json.dumps({"phone": a.phone, "hash": r.phone_code_hash}))
            save(c)
            print("code sent; now: tg.py sign-in <code>")
            return
        if a.cmd == "sign-in":
            p = json.loads(PENDING.read_text())
            try:
                await c.sign_in(p["phone"], a.code, phone_code_hash=p["hash"])
            except SessionPasswordNeededError:
                if not a.password:
                    sys.exit("2FA password needed: tg.py sign-in <code> <password>")
                await c.sign_in(password=a.password)
            PENDING.unlink(missing_ok=True)
            save(c)
            me = await c.get_me()
            print(f"logged in as {me.first_name} (@{me.username})")
            return

        if a.cmd == "login":
            await c.start(phone=lambda: input("Phone number: ").strip(),
                          code_callback=lambda: input("Code from Telegram: ").strip())
            save(c)
            me = await c.get_me()
            print(f"\nDone: logged in as {me.first_name} (@{me.username}).")
            return

        if a.cmd == "qr-login":
            import qrcode, time
            st = HERE / "qr_status.txt"
            qr = await c.qr_login()
            deadline = time.time() + 300
            while time.time() < deadline:
                qrcode.make(qr.url).save(HERE / "qr.png")
                st.write_text("waiting")
                try:
                    await qr.wait(timeout=25)
                    break
                except asyncio.TimeoutError:
                    await qr.recreate()
                except SessionPasswordNeededError:
                    save(c); st.write_text("need_password"); return
            else:
                st.write_text("expired"); return
            save(c)
            me = await c.get_me()
            st.write_text(f"ok {me.first_name} @{me.username}")
            return

        if not await c.is_user_authorized():
            sys.exit("not logged in: run send-code, then sign-in")
        me = await c.get_me()

        if a.cmd == "chats":
            async for d in c.iter_dialogs(limit=a.n):
                u = f"  [{d.unread_count}]" if d.unread_count else ""
                last = (d.message.message or "").replace("\n", " ")[:60] if d.message else ""
                print(f"{d.name}{u}  — {last}")
        elif a.cmd == "unread":
            any_ = False
            async for d in c.iter_dialogs():
                if d.unread_count and not d.archived and (a.all or not d.is_channel or d.is_group):
                    any_ = True
                    print(f"\n== {d.name} ({d.unread_count})")
                    msgs = await c.get_messages(d, limit=min(d.unread_count, a.n))
                    for m in reversed(msgs):
                        print(fmt(m, me.id))
            if not any_:
                print("no unread")
        elif a.cmd == "read":
            d = await find_chat(c, a.chat)
            print(f"== {d.name}")
            msgs = await c.get_messages(d, limit=a.n)
            for m in reversed(msgs):
                print(fmt(m, me.id))
        elif a.cmd == "send":
            d = await find_chat(c, a.chat)
            m = await c.send_message(d, a.text)
            print(f"sent to {d.name} at {m.date.astimezone():%H:%M}")
        elif a.cmd == "scheduled":
            from telethon.tl.functions.messages import GetScheduledHistoryRequest
            from zoneinfo import ZoneInfo
            tz = TZ
            d = await find_chat(c, a.chat)
            r = await c(GetScheduledHistoryRequest(peer=d.input_entity, hash=0))
            msgs = sorted(getattr(r, "messages", []), key=lambda m: m.date)
            print(f"== {d.name}: {len(msgs)} scheduled")
            for m in msgs:
                t = (m.date.astimezone(tz) if tz else m.date.astimezone()).strftime("%a %d.%m %H:%M")
                kind = type(m.media).__name__.replace("MessageMedia", "").lower() if m.media else "text"
                print(f"{t}  id={m.id}  [{kind}]" + (f"  {(m.message or '').replace(chr(10),' ')[:80]}" if a.text else ""))
        elif a.cmd == "schedule":
            from datetime import datetime
            from zoneinfo import ZoneInfo
            when = datetime.strptime(a.at, "%Y-%m-%d %H:%M").replace(tzinfo=TZ) if TZ else datetime.strptime(a.at, "%Y-%m-%d %H:%M").astimezone()
            d = await find_chat(c, a.chat)
            text = Path(a.text[1:]).read_text() if a.text.startswith("@") and Path(a.text[1:]).exists() else a.text
            if a.file:
                m = await c.send_file(d, a.file, caption=text or None, schedule=when)
            else:
                m = await c.send_message(d, text, schedule=when)
            print(f"scheduled in {d.name} for {when:%d.%m %H:%M} (id={m.id})")
        elif a.cmd == "send-file":
            d = await find_chat(c, a.chat)
            m = await c.send_file(d, a.path, caption=a.caption or None)
            print(f"sent file to {d.name} at {m.date.astimezone():%H:%M}")
    finally:
        await c.disconnect()


p = argparse.ArgumentParser(description="Telegram CLI")
s = p.add_subparsers(dest="cmd", required=True)
s.add_parser("send-code").add_argument("phone")
s.add_parser("qr-login")
s.add_parser("login")
x = s.add_parser("sign-in"); x.add_argument("code"); x.add_argument("password", nargs="?")
x = s.add_parser("chats"); x.add_argument("-n", type=int, default=30)
x = s.add_parser("unread"); x.add_argument("-n", type=int, default=10); x.add_argument("--all", action="store_true", help="include channels")
x = s.add_parser("read"); x.add_argument("chat"); x.add_argument("-n", type=int, default=20)
x = s.add_parser("send"); x.add_argument("chat"); x.add_argument("text")
x = s.add_parser("send-file"); x.add_argument("chat"); x.add_argument("path"); x.add_argument("caption", nargs="?")
x = s.add_parser("scheduled"); x.add_argument("chat"); x.add_argument("--text", action="store_true", help="show post text")
x = s.add_parser("schedule"); x.add_argument("chat"); x.add_argument("at", help="YYYY-MM-DD HH:MM, local time (or TG_TZ)"); x.add_argument("text", help="text or @file.txt"); x.add_argument("--file")
asyncio.run(main(p.parse_args()))
