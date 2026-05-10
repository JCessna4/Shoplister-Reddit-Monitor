# Reddit API setup for grassroots-marketing

One-time setup. About 10 minutes.

## 1. Pick which Reddit account to use

Strongly recommend a dedicated outreach account, NOT your personal one. Build it up first:

- 50+ comment karma minimum before using for outreach
- Comment genuinely in your target subs (r/flipping, r/Ebay, etc.) for a couple of weeks
- Real-looking profile (avatar, bio, post history)

Reddit's API works from any account, but most reseller subs auto-remove low-karma posters via AutoModerator regardless of what the API allows. The API does not bypass subreddit rules.

## 2. Register a Reddit script app

1. Log in as the outreach account
2. Go to https://www.reddit.com/prefs/apps
3. Scroll to the bottom, click "are you a developer? create an app..."
4. Fill in:
   - **name**: hermes-grassroots (anything works)
   - **type**: select "script" (NOT web app)
   - **redirect uri**: `http://localhost:8080` (unused for script type but required)
   - leave description and about-url blank
5. Click "create app"
6. Note two values from the new app box:
   - **client_id** — the string under "personal use script" (looks like `Abc123Xyz_456`)
   - **client_secret** — the string next to "secret"

## 3. Add credentials to ~/.hermes/.env

Edit `~/.hermes/.env` and add (replace placeholders with your values):

```
REDDIT_CLIENT_ID=your_client_id_here
REDDIT_CLIENT_SECRET=your_client_secret_here
REDDIT_USERNAME=your_outreach_account_username
REDDIT_PASSWORD=your_outreach_account_password
```

`ANTHROPIC_API_KEY` should already be set if Hermes is running. If not, add it too.

## 4. Install Python dependencies

From the skill's scripts directory:

```
cd ~/.hermes/skills/social-media/grassroots-marketing/scripts
pip install -r requirements.txt
```

If Hermes uses a virtualenv, activate it first.

## 5. Test with a dry run

```
python reddit_monitor.py --dry-run
```

This scans the target subs and prints what it WOULD queue, without writing anything to the DB. If matches print out, you're wired up.

Common errors:
- `Missing env vars: [...]` — recheck step 3.
- `401 HTTP response` from PRAW — username/password wrong, or 2FA is on (use an app password if so).
- `received 401 HTTP response` with no detail — client_id or client_secret wrong.

## 6. Real run

```
python reddit_monitor.py
```

Then review the queue:

```
python review_queue.py
```

Approve copies the reply to your clipboard and prints the Reddit URL. You click the URL, paste, post.

## 7. Schedule (optional)

Two options.

**System cron** (simplest). `crontab -e` and add — every 30 min during US daytime, adjust the hour range for your timezone:

```
*/30 9-21 * * * cd ~/.hermes/skills/social-media/grassroots-marketing/scripts && /usr/bin/python3 reddit_monitor.py >> ~/.hermes/logs/grassroots.log 2>&1
```

**Hermes's own scheduler** (`~/.hermes/cron/`): see existing entries there for the format if you prefer to keep all scheduled work in one place.

## Etiquette reminders

The monitor surfaces drafts. The reply you send is YOU clicking paste in YOUR browser. Don't shortcut that — automating the post is what gets accounts and the domain banned.

Pace yourself. The queue might surface 20 drafts a day. Sending all 20 in an hour from a fresh account looks like a bot pattern. Spread them across the day, skip ones that don't feel right after re-reading, and don't reply to anything older than a few days.
