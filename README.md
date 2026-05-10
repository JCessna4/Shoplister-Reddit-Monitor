# Shoplister Reddit Monitor

Personal-use Python script that scans a small set of public subreddits (r/flipping, r/Ebay, r/Entrepreneur, r/side_hustle, r/reselling, r/ThriftStoreHauls, r/BeginnerWoodWorking) for posts where users discuss eBay or Shopify listing difficulties, scores intent with an LLM, and drafts suggested replies that the operator reviews and posts manually from their browser.

This repository accompanies a Reddit Data API access request. It exists so a Reddit reviewer can verify exactly what the script does.

## Architecture

- **Reddit access:** Read-only, via [PRAW](https://praw.readthedocs.io/) (Reddit's official Python wrapper for the Data API). Authenticated as a `script`-type OAuth client.
- **Volume:** ~400 read calls per scan, scheduled every 30 minutes during US daytime. Averages well under 1 query per minute.
- **Posting:** Never via the API. Approved drafts are copied to the operator's clipboard; the operator pastes and posts manually in a browser.
- **Storage:** Local SQLite at `data/queue.db` (gitignored). Stores post IDs already evaluated, drafted replies pending review, and an audit log of approved replies. Reddit content is stored only ephemerally for the operator's review.
- **AI training:** Reddit content is sent to Anthropic's Claude API for one-shot intent scoring and reply drafting per post. Content is not retained beyond the immediate API call and is not used to train any model.

## Files

- `reddit_monitor.py` — the scanner. Walks target subs, filters by trigger phrases and author age/karma, calls Claude to score and draft, writes pending drafts to SQLite.
- `review_queue.py` — CLI that walks pending drafts. Operator approves (copy to clipboard), edits, or rejects each.
- `schema.sql` — SQLite schema (created on first run).
- `setup.md` — operator setup walkthrough: Reddit app registration, `.env` configuration, dependency install, dry-run test, optional cron schedule.
- `requirements.txt` — Python dependencies.

## Compliance posture

- **Data API Terms:** Read-only access at low volume, well under the 100 QPM Free Access rate limit. Honest user_agent string identifying the script and the operator's account. No Reddit content redistribution. No model training on Reddit content.
- **Subreddit rules:** Posting is human-reviewed and human-executed, in-browser. AutoMod and subreddit-specific anti-self-promotion rules apply normally to the operator's posting account, not bypassed by the API.
- **Account hygiene:** Setup doc recommends a dedicated outreach account with at least 50 comment karma built up via genuine participation before use.
- **Use case:** Single-operator marketing assistance for [shoplister.ai](https://shoplister.ai), a SaaS that helps eBay/Shopify sellers create listings faster. Commercial use, low volume.

## License

MIT
