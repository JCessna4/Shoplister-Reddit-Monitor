#!/usr/bin/env python3
"""
Reddit monitor for ShopLister grassroots outreach.

Scans target subreddits for pain-point posts, scores intent with Claude,
drafts replies in the ShopLister voice, and queues them for human review.

Posting is NOT automated. Drafts go to ./data/queue.db and are reviewed via
review_queue.py; the human posts manually from their browser. This is
intentional — keeps us on the right side of subreddit anti-spam rules
(AutoMod enforces them independent of API access) and Reddit's ToS.

Voice rules embedded in DRAFT_PROMPT mirror the parent SKILL.md. If you
change the voice in SKILL.md, update DRAFT_PROMPT here too.
"""

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import praw
import prawcore
from anthropic import Anthropic
from dotenv import load_dotenv

SCRIPT_DIR = Path(__file__).resolve().parent
DB_PATH = SCRIPT_DIR / "data" / "queue.db"
SCHEMA_PATH = SCRIPT_DIR / "schema.sql"
ENV_PATH = Path.home() / ".hermes" / ".env"

# Mirrors target communities in SKILL.md
TARGET_SUBS = [
    "flipping",
    "Ebay",
    "Entrepreneur",
    "side_hustle",
    "reselling",
    "ThriftStoreHauls",
    "BeginnerWoodWorking",
]

# Pain-point phrases (case-insensitive substring match against title + body)
TRIGGERS = [
    "how do i write a good ebay listing",
    "how to write",
    "takes me forever to list",
    "pile of things to sell",
    "listing is such a hassle",
    "listings aren't getting views",
    "not selling",
    "ebay title",
    "how to describe items",
    "listing tool",
    "list faster",
    "vendoo",
    "list perfectly",
    "crosslist",
    "burnout",
    "how do you list so fast",
    "listing software",
    "ebay templates",
    "list 100 items",
    "tired of listing",
    "automate listing",
    "describe my item",
    "writing descriptions",
]

MIN_ACCOUNT_AGE_DAYS = 30
MIN_COMMENT_KARMA = 10
MAX_POST_AGE_DAYS = 7
POSTS_PER_SUB = 50
INTENT_THRESHOLD = 3
ANTHROPIC_MODEL = "claude-sonnet-4-6"

DRAFT_PROMPT = """You are drafting a Reddit reply for ShopLister grassroots outreach.

ShopLister (shoplister.ai) scans product photos and generates eBay/Shopify
listing titles, descriptions, SEO and meta tags. Free tier: 5 listings/month.
Pitch is "create a listing in 30 seconds from a phone photo."

VOICE — this is the most important part. Get this wrong and nothing else matters.
- Casual, natural, conversational, like texting a friend
- NO bullet points, NO bold, NO structured lists, NO headers
- General statements that imply value rather than feature lists:
    "I list so much more stuff now in half the time"
    "honestly so worth it"
    "wish I found it sooner"
- The aha moment framing: "after my 5 free listings I realized this app was
  going to make me money and save me a lot of time"
- Lead with the pain, then the aha moment
- Short sentences. Don't over-explain.
- Reference what THEY specifically said, never drop a generic response
- NEVER use: utilize, streamline, optimize, game-changer, revolutionize, leverage

GOOD example reply:
"dude same, I used to dread listing days. stumbled on shoplister.ai a while
back and it just scans your photo and writes the whole thing for you. I list
way more stuff now in way less time. there's a free tier too so you can try
it without paying anything"

BAD (sounds like a bot, never write like this):
"ShopLister AI offers several key features including AI-generated titles,
SEO optimization, and eBay/Shopify integration that can significantly
improve your listing workflow."

TASK — score intent 1 to 5:
  1 = unrelated to listing pain
  2 = tangentially related
  3 = expressing listing frustration but not asking for solutions
  4 = clearly looking for a way to list faster or better
  5 = explicitly asking for tool recommendations

Only draft a reply if intent >= 3. The reply MUST reference something specific
the OP said.

Return ONLY valid JSON, no other text:
{
  "intent": <int 1-5>,
  "reason": "<one short sentence>",
  "reply": "<the reply text, or null if intent < 3>"
}

POST CONTEXT:
Subreddit: r/{sub}
Title: {title}
Body:
{body}

Author: u/{author} (account age: {age} days, comment karma: {karma})

Author's recent activity (for context, do not reference directly):
{history}
"""


def load_env():
    if not ENV_PATH.exists():
        sys.exit(f"Missing {ENV_PATH}. See scripts/setup.md.")
    load_dotenv(ENV_PATH)
    required = ["REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET",
                "REDDIT_USERNAME", "REDDIT_PASSWORD", "ANTHROPIC_API_KEY"]
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        sys.exit(f"Missing env vars: {missing}. See scripts/setup.md.")


def open_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    fresh = not DB_PATH.exists()
    conn = sqlite3.connect(DB_PATH)
    if fresh:
        conn.executescript(SCHEMA_PATH.read_text())
        conn.commit()
    return conn


def already_seen(db, post_id):
    return db.execute("SELECT 1 FROM seen WHERE post_id=?", (post_id,)).fetchone() is not None


def mark_seen(db, post_id):
    db.execute("INSERT OR IGNORE INTO seen(post_id) VALUES (?)", (post_id,))


def matches_trigger(text):
    low = text.lower()
    return any(t in low for t in TRIGGERS)


def author_context(redditor):
    """Returns (history_text, account_age_days, comment_karma). Safe on errors."""
    try:
        age = (datetime.now(timezone.utc).timestamp() - redditor.created_utc) / 86400
        karma = redditor.comment_karma or 0
        recent = []
        try:
            recent.extend(list(redditor.submissions.new(limit=5)))
        except Exception:
            pass
        try:
            recent.extend(list(redditor.comments.new(limit=10)))
        except Exception:
            pass
        lines = []
        for x in recent[:8]:
            snippet = getattr(x, "title", None) or (getattr(x, "body", "") or "")[:140]
            sub_name = getattr(getattr(x, "subreddit", None), "display_name", "?")
            lines.append(f"- [r/{sub_name}] {snippet}")
        return "\n".join(lines) if lines else "(no recent activity)", int(age), int(karma)
    except Exception:
        return "(unavailable)", 0, 0


def draft_for_post(claude, post, history, age, karma):
    prompt = DRAFT_PROMPT.format(
        sub=post.subreddit.display_name,
        title=post.title,
        body=(post.selftext or "")[:2000],
        author=post.author.name if post.author else "[deleted]",
        age=age,
        karma=karma,
        history=history,
    )
    resp = claude.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    text = resp.content[0].text.strip()
    # Strip markdown code fences if Claude wrapped the JSON
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        if text.startswith("json"):
            text = text[4:].strip()
    return json.loads(text)


def save_draft(db, post, parsed):
    db.execute("""
        INSERT OR REPLACE INTO drafts
            (post_id, sub, author, title, url, intent, reason, reply, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
    """, (
        post.id,
        post.subreddit.display_name,
        post.author.name if post.author else "[deleted]",
        post.title,
        f"https://reddit.com{post.permalink}",
        parsed["intent"],
        parsed.get("reason", ""),
        parsed["reply"],
        datetime.now(timezone.utc).isoformat(),
    ))


def scan(dry_run=False):
    load_env()
    db = open_db()
    reddit = praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        username=os.environ["REDDIT_USERNAME"],
        password=os.environ["REDDIT_PASSWORD"],
        user_agent=f"hermes-grassroots/0.1 by u/{os.environ['REDDIT_USERNAME']}",
    )
    claude = Anthropic()

    queued = 0
    skipped = 0
    now = datetime.now(timezone.utc).timestamp()

    for sub_name in TARGET_SUBS:
        try:
            sub = reddit.subreddit(sub_name)
            for post in sub.new(limit=POSTS_PER_SUB):
                if already_seen(db, post.id):
                    continue
                mark_seen(db, post.id)

                age_days = (now - post.created_utc) / 86400
                if age_days > MAX_POST_AGE_DAYS:
                    skipped += 1
                    continue

                text = (post.title or "") + " " + (post.selftext or "")
                if not matches_trigger(text):
                    skipped += 1
                    continue

                if not post.author:
                    skipped += 1
                    continue

                history, author_age, karma = author_context(post.author)
                if author_age < MIN_ACCOUNT_AGE_DAYS or karma < MIN_COMMENT_KARMA:
                    skipped += 1
                    continue

                try:
                    parsed = draft_for_post(claude, post, history, author_age, karma)
                except Exception as e:
                    print(f"  [{post.id}] draft failed: {e}", file=sys.stderr)
                    continue

                if parsed.get("intent", 0) < INTENT_THRESHOLD or not parsed.get("reply"):
                    skipped += 1
                    continue

                print(f"  [{post.id}] r/{sub_name} intent={parsed['intent']} "
                      f"— {post.title[:80]}")
                if not dry_run:
                    save_draft(db, post, parsed)
                queued += 1
        except prawcore.exceptions.PrawcoreException as e:
            print(f"r/{sub_name}: API error: {e}", file=sys.stderr)
            continue

    db.commit()
    db.close()
    print(f"\nDone. Queued {queued} new draft(s). Skipped {skipped}.")
    if dry_run:
        print("(dry-run: nothing written to DB)")


def main():
    dry = "--dry-run" in sys.argv
    scan(dry_run=dry)


if __name__ == "__main__":
    main()
