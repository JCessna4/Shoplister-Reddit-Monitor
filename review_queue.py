#!/usr/bin/env python3
"""
Review pending Reddit outreach drafts. CLI walkthrough — approve, edit, reject.

Approved drafts are copied to the clipboard and the Reddit URL is printed,
ready to paste into the browser. Posting is manual: this is by design.
"""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DB_PATH = SCRIPT_DIR / "data" / "queue.db"


def copy_to_clipboard(text):
    """Try several clipboard backends. Returns True on success."""
    # WSL: clip.exe is always available on Windows hosts and works reliably.
    # On native Linux: wl-copy (Wayland) or xclip (X11). On macOS: pbcopy.
    for cmd in (["clip.exe"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["pbcopy"]):
        if shutil.which(cmd[0]):
            try:
                p = subprocess.run(cmd, input=text, text=True, timeout=5,
                                   capture_output=True)
                if p.returncode == 0:
                    return True
            except Exception:
                continue
    try:
        import pyperclip
        pyperclip.copy(text)
        return True
    except Exception:
        return False


def fetch_pending(db):
    return db.execute("""
        SELECT post_id, sub, author, title, url, intent, reason, reply
        FROM drafts WHERE status = 'pending'
        ORDER BY intent DESC, created_at ASC
    """).fetchall()


def update_status(db, post_id, status, final_text=None):
    db.execute("UPDATE drafts SET status=?, reviewed_at=? WHERE post_id=?",
               (status, datetime.now(timezone.utc).isoformat(), post_id))
    if status == "sent" and final_text is not None:
        db.execute("INSERT OR REPLACE INTO sent(post_id, final_text) VALUES (?, ?)",
                   (post_id, final_text))
    db.commit()


def edit_text(initial):
    """Open $EDITOR (or nano) with the initial text. Returns edited text."""
    editor = os.environ.get("EDITOR", "nano")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(initial)
        path = f.name
    try:
        subprocess.call([editor, path])
        with open(path) as f:
            return f.read().rstrip()
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass


def review_one(db, row, idx, total):
    post_id, sub, author, title, url, intent, reason, reply = row
    print()
    print("=" * 72)
    print(f"[{idx}/{total}]  intent={intent}  r/{sub}  u/{author}")
    print(f"Title: {title}")
    print(f"Link:  {url}")
    print(f"Why:   {reason}")
    print("-" * 72)
    print("Draft reply:")
    print()
    print(reply)
    print()
    print("-" * 72)
    while True:
        choice = input("[a]pprove  [e]dit  [r]eject  [s]kip  [q]uit > ").strip().lower()
        if choice == "a":
            if copy_to_clipboard(reply):
                print(f"\n  Copied to clipboard. Open: {url}")
            else:
                print("\n  (clipboard unavailable, copy manually from above)")
                print(f"  Open: {url}")
            update_status(db, post_id, "sent", reply)
            return "next"
        if choice == "e":
            edited = edit_text(reply)
            if not edited.strip():
                print("  Empty after edit, treating as reject.")
                update_status(db, post_id, "rejected")
                return "next"
            print()
            print("Edited reply:")
            print(edited)
            print()
            confirm = input("[a]pprove this  [r]eject  [s]kip > ").strip().lower()
            if confirm == "a":
                if copy_to_clipboard(edited):
                    print(f"\n  Copied to clipboard. Open: {url}")
                else:
                    print(f"\n  (clipboard unavailable) Open: {url}")
                update_status(db, post_id, "sent", edited)
                return "next"
            if confirm == "r":
                update_status(db, post_id, "rejected")
                return "next"
            return "next"
        if choice == "r":
            update_status(db, post_id, "rejected")
            return "next"
        if choice == "s":
            return "next"
        if choice == "q":
            return "quit"


def main():
    if not DB_PATH.exists():
        sys.exit(f"No queue DB at {DB_PATH}. Run reddit_monitor.py first.")
    db = sqlite3.connect(DB_PATH)
    rows = fetch_pending(db)
    if not rows:
        print("No pending drafts. Run reddit_monitor.py to scan for new posts.")
        return
    print(f"{len(rows)} pending draft(s).")
    for idx, row in enumerate(rows, 1):
        action = review_one(db, row, idx, len(rows))
        if action == "quit":
            break
    print("\nDone.")


if __name__ == "__main__":
    main()
