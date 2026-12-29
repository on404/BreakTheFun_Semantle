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
import urllib.parse
import urllib.request
from html import escape

SITE_URL = "https://on404.github.io/BreakTheFun_Semantle/"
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
    if status.get("outcome") != "solved":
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
    with urllib.request.urlopen(f"{API}/bot{token}/sendMessage", data=data, timeout=20) as r:
        ok = json.load(r).get("ok")
    print("Posted to Telegram." if ok else "Telegram refused the message.")


if __name__ == "__main__":
    main(*(sys.argv[1:3] if len(sys.argv) >= 3 else ("status.json", "site/data/answers.json")))
