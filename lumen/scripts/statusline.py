#!/usr/bin/env python3
"""One-line Lumen status for Claude Code's statusLine. Reads lumen/data/status.json."""
import json
import os
import sys
import time

STALE_SECONDS = 5
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "status.json")


def format_line(st, now):
    if not st or now - float(st.get("ts", 0)) > STALE_SECONDS:
        return "Lumen: offline"
    parts = []
    if st.get("blackout"):
        parts.append("BLACKOUT")
    else:
        follow = st.get("follow")
        if follow == "live":
            parts.append("Follow screen")
        elif follow in ("lost", "waiting"):
            parts.append("Follow screen (no picture)")
        else:
            parts.append(st.get("look") or "Custom")
        if st.get("effect"):
            parts.append(f"fx {st['effect']}")
    parts.append(f"{st.get('master', 100)}%")
    if st.get("online"):
        head = "Lumen ●"
    else:
        head = "Lumen ○ no adapter ·"
    return head + " " + " · ".join(parts)


def main():
    try:
        sys.stdin.close()
    except Exception:
        pass
    try:
        with open(PATH) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = None
    print(format_line(st, time.time()))


if __name__ == "__main__":
    main()
