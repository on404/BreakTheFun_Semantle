#!/usr/bin/env python3
"""
Posts the day's word to a Telegram channel or chat when a run has just cracked it.
The word is sent as a Telegram spoiler (hidden until tapped).

Set two repository secrets (Settings -> Secrets and variables -> Actions):
  TELEGRAM_BOT_TOKEN  from @BotFather
  TELEGRAM_CHAT_ID    e.g. @your_channel (add the bot to the channel as an admin)
Without them this does nothing.

    python notify.py status.json site/data/answers.json
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from html import escape

SITE_URL = "https://on404.github.io/BreakTheFun_Semantle/"
CHANNEL = "BreakTheFun_Semantle"      # the public channel the website links to
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")


def main(status_path: str, answers_path: str) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram not set up (no TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID); skipping.")
        return
    try:
        with open(status_path, encoding="utf-8") as f:
            status = json.load(f)
    except (OSError, ValueError):
        print("No status file; skipping.")
        return
    again = os.environ.get("ANNOUNCE_AGAIN") == "true" and status.get("outcome") == "already_solved"   # asked for by hand
    if status.get("outcome") != "solved" and not again:
        print(f"Nothing new to announce ({status.get('outcome')}).")
        return
    with open(answers_path, encoding="utf-8") as f:
        entry = next(e for e in json.load(f) if e.get("date") == status.get("date"))
    text = (f"🔓 <b>סמנטעל #{entry['puzzle']}</b> פוצח ב־{entry['guesses']} ניחושים\n"
            f"המילה היומית: <tg-spoiler>{escape(entry['word'])}</tg-spoiler>\n"
            f"רמזים בלי ספוילרים: {SITE_URL}puzzle-{entry['puzzle']}.html")
    data = urllib.parse.urlencode({"chat_id": chat, "text": text, "parse_mode": "HTML",
                                   "disable_web_page_preview": "true",
                                   "disable_notification": "true"}).encode()   # silent: it is the middle of the night
    try:
        with urllib.request.urlopen(f"{API}/bot{token}/sendMessage", data=data, timeout=20) as r:
            reply = json.load(r)
            ok = reply.get("ok")
    except urllib.error.HTTPError as e:         # Telegram's own reason, e.g. "chat not found"
        print(f"::warning::Telegram refused the message: {e.code} {e.read().decode('utf-8', 'replace')[:200]}")
        return
    print("Posted to Telegram." if ok else "Telegram refused the message.")
    if ok:
        same = ((reply.get("result") or {}).get("chat") or {}).get("username", "").lower() == CHANNEL.lower()
        print("It is the channel the website links to." if same else "::warning::The website links to another Telegram channel than the one posted to.")


if __name__ == "__main__":
    main(*(sys.argv[1:3] if len(sys.argv) >= 3 else ("status.json", "site/data/answers.json")))
