#!/usr/bin/env python3
"""
The picture people see when a puzzle's link is shared (WhatsApp, Telegram, Facebook): its number and
how many guesses the solver needed. Never the word. Drawn onto site/icons/og-day.png.
"""
import os
import re

CARDS = 30      # the newest puzzles get their own picture (about 150 KB each); older ones the general card
RIGHT = 1130    # Hebrew starts at this edge


def _line(draw, fonts, text, top, fill):
    """One right-to-left line: Hebrew letters are drawn in reverse, numbers and signs as they are."""
    x = RIGHT
    for run in re.findall(r"[\u0590-\u05ff]+|[^\u0590-\u05ff]+", text):
        hebrew = "\u0590" <= run[0] <= "\u05ff"
        # signs around a number keep their right-to-left places: ' #17.' is drawn as '. #17' would read
        parts = [run] if hebrew else re.findall(r"#?\d+|.", run)
        for part in parts:
            font = fonts[0] if hebrew else fonts[1]
            shown = part[::-1] if hebrew else part
            x -= draw.textlength(shown, font=font)
            draw.text((x, top), shown, font=font, fill=fill, anchor="ls")


def make(out_dir: str, records: list) -> set:
    """Writes icons/day/<number>.png for the newest puzzles; returns their numbers."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        font = lambda script, weight, size: ImageFont.truetype(
            os.path.join(out_dir, "fonts", f"rubik-{script}-{weight}-normal{'-core' if script == 'latin' else ''}.woff2"), size,
            layout_engine=ImageFont.Layout.BASIC)
        big = font("hebrew", 800, 104), font("latin", 800, 104)
        mid = font("hebrew", 700, 46), font("latin", 700, 46)
        base = Image.open(os.path.join(out_dir, "icons", "og-day.png")).convert("RGB")
    except Exception as e:              # a missing library or file must never stop the nightly site
        print(f"Share pictures skipped: {e}")
        return set()
    done = set()
    os.makedirs(os.path.join(out_dir, "icons", "day"), exist_ok=True)
    days = sorted((e for e in records if e.get("word") and e.get("puzzle") and e.get("guesses")), key=lambda e: e["puzzle"])
    for e in days[-CARDS:]:
        card = base.copy()
        d = ImageDraw.Draw(card)
        _line(d, big, f"סמנטעל #{e['puzzle']}", 210, "#f5eefa")
        _line(d, mid, f"הבוט פתר ב-{e['guesses']} ניחושים.", 290, "#d3aee6")
        _line(d, mid, "כמה ייקח לכם?", 352, "#d3aee6")
        card.save(os.path.join(out_dir, "icons", "day", f"{e['puzzle']}.png"))
        done.add(e["puzzle"])
    return done
