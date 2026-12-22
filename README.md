# Instagram Content Agent

An AI agent that runs the content side of an Instagram page: it **researches trends, writes and renders Reels, publishes them through the official Instagram API after you approve them, and learns from each post's performance** which hooks and posting times work best.

```
trends (Reddit, Hacker News, Google Trends)
   → pick an unused topic in the niche
   → plan: hook style + posting hour (learned from past posts)
   → script: hook, 5 beats, caption, call to action (Gemini / local Ollama / template)
   → hashtags: core + growth + long-tail mix, no repeats from recent posts
   → render: 1080x1920 H.264 Reel with slow zoom and progress bar (Pillow + ffmpeg)
   → YOU approve  →  publish via Instagram Graph API (resumable upload)
   → insights (views, reach, likes, comments, saves, shares) → learning
```

![Sample hook slide](docs/sample_hook.png)

## Why it's built this way
- **Official API only.** Publishing uses the Instagram Graph API (container → upload → publish). No password logins, no auto-follow, no DMs, so the account isn't put at risk.
- **Human in the loop.** `draft` never posts. Only `approve ID` publishes.
- **It learns.** Each Reel gets an engagement score from its insights: `(likes + 2×comments + 3×saves + 3×shares) / reach`. An epsilon-greedy bandit tries every hook style and time slot first, then mostly picks the best one and keeps exploring 20% of the time (`learn.py`).
- **Always produces something.** If a trend source is down or no LLM key is set, it falls back (other sources, then template scripts), and LLM output is validated before use.

## Quick start
```bash
pip install -r requirements.txt        # plus ffmpeg on PATH
python -m igagent trends               # what's trending in the niche
python -m igagent draft                # makes out/<date>-<id>-<topic>/reel.mp4 + caption.txt
python -m igagent approve 1 --dry-run  # shows exactly what would be posted
```
Optional: `GEMINI_API_KEY=...` (free tier) or `OLLAMA_MODEL=llama3.2` for LLM-written scripts. Edit `niche.json` to change the page's topic, sources and hashtag pools.

## Instagram setup (one time)
1. Switch the Instagram account to a **Professional** (Creator or Business) account.
2. At developers.facebook.com create an app, add the **Instagram** product ("API setup with Instagram login") and add the account as a tester.
3. Generate a token with `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_insights`, then set:
   ```bash
   IG_USER_ID=...  IG_ACCESS_TOKEN=...
   python -m igagent approve 1            # publishes the Reel
   python -m igagent insights             # later: pulls metrics
   python -m igagent report               # what it has learned
   ```

## Automation with n8n
`n8n/workflow.json`: every morning at 08:00 it makes a draft; every Sunday it pulls insights and prints the learning report. Set `IG_AGENT_DIR` to this folder. Approval stays manual.

## Project layout
| File | What it does |
|---|---|
| `igagent/trends.py` | Free trend sources, niche filter, de-duplication |
| `igagent/script.py` | LLM script writer with validation and template fallback |
| `igagent/hashtags.py` | Hashtag pool mix |
| `igagent/render.py` | Reel video renderer |
| `igagent/instagram.py` | Graph API client: Reels publishing and insights |
| `igagent/learn.py` | Engagement score and bandit planner |
| `igagent/db.py` | SQLite: drafts, posts, insights |
| `igagent/cli.py` | Commands |

## Tests
`pytest` runs 10 tests: hashtag rules, caption limits, LLM validation, the learning loop, the database, trend fallbacks and the full Graph API publish flow (mocked HTTP).

## Credits
The hashtag pool strategy (40% core / 40% growth / 20% long-tail, skip tags from the last 5 posts) is adapted from [alsk1992/instagram-ai-agent](https://github.com/alsk1992/instagram-ai-agent) (MIT licence). Everything else is written for this project.

## Licence
MIT
