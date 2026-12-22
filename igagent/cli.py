"""Instagram Content Agent: trend research -> Reel draft -> human approval -> publish -> learn.

  python -m igagent trends                 # what's trending in the niche
  python -m igagent draft [--topic T]      # plan, script and render a Reel draft
  python -m igagent list                   # drafts and their status
  python -m igagent approve ID             # publish draft ID via the Instagram API
  python -m igagent approve ID --dry-run   # show exactly what would be posted
  python -m igagent insights               # pull metrics for published Reels
  python -m igagent report                 # what the agent has learned so far

Nothing is published without the approve step.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from . import db, learn, render, script, trends
from .hashtags import build_hashtags, format_hashtags

ROOT = Path(__file__).resolve().parent.parent
MAX_CAPTION = 2200
MAX_TAGS = 30


def load_niche(path: str | None) -> dict:
    return json.loads(Path(path or ROOT / "niche.json").read_text(encoding="utf-8"))


def caption_for(s: dict, tags: list[str]) -> str:
    body = f"{s['caption']}\n\n{s.get('cta', '')}\n.\n.\n{format_hashtags(tags[:MAX_TAGS])}".strip()
    return body[:MAX_CAPTION]


def recent_tags(con, n: int = 5) -> set[str]:
    rows = con.execute("SELECT script FROM drafts WHERE status='published' ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return {t for r in rows for t in json.loads(r["script"]).get("hashtags", [])}


def cmd_trends(a, niche, con):
    for t in trends.collect(niche)[: a.n]:
        print(f"{t['score']:>8}  {t['source']:<22} {t['title']}")


def cmd_draft(a, niche, con):
    plan = learn.plan_next(db.performance_rows(con), epsilon=niche.get("explore_rate", 0.2))
    topic = a.topic
    if not topic:
        found = trends.collect(niche)
        used = {r["topic"].lower() for r in con.execute("SELECT topic FROM drafts")}
        topic = next((t["title"] for t in found if t["title"].lower() not in used), None) or niche["fallback_topics"][0]
    s = script.write(topic, plan["hook_style"], niche["name"])
    s["hashtags"] = build_hashtags(niche["hashtags"], niche.get("hashtags_per_post", 10), recent_tags(con))
    s["post_hour"] = plan["hour"]
    draft_id = db.add_draft(con, topic, plan["hook_style"], s)
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:40]
    out = ROOT / "out" / f"{datetime.now():%Y%m%d}-{draft_id}-{slug}"
    reel = render.render(s, out, music=a.music, palette_idx=draft_id)
    (out / "caption.txt").write_text(caption_for(s, s["hashtags"]), encoding="utf-8")
    (out / "script.json").write_text(json.dumps({"topic": topic, "plan": plan, **s}, indent=2, ensure_ascii=False), encoding="utf-8")
    db.set_status(con, draft_id, "draft", str(reel))
    print(f"Draft {draft_id}: {topic}\n  hook style {plan['hook_style']} (script by {s.get('source')}), suggested hour {plan['hour']}:00\n  {reel}")


def cmd_list(a, niche, con):
    for r in con.execute("SELECT id, status, hook_style, topic FROM drafts ORDER BY id DESC LIMIT 30"):
        print(f"{r['id']:>4}  {r['status']:<10} {r['hook_style']:<13} {r['topic']}")


def cmd_approve(a, niche, con):
    d = db.get_draft(con, a.id)
    if d["status"] == "published":
        sys.exit(f"Draft {a.id} is already published.")
    cap = caption_for(d["script"], d["script"].get("hashtags", []))
    if a.dry_run:
        print(f"Would publish {d['video_path']}\n--- caption ---\n{cap}")
        return
    from .instagram import Instagram
    media_id, link = Instagram().post_reel(Path(d["video_path"]), cap)
    db.add_post(con, media_id, a.id, datetime.now().hour, link)
    db.set_status(con, a.id, "published")
    print(f"Published draft {a.id} as {media_id} {link or ''}")


def cmd_reject(a, niche, con):
    db.set_status(con, a.id, "rejected")
    print(f"Draft {a.id} rejected.")


def cmd_insights(a, niche, con):
    from .instagram import Instagram
    ig = Instagram()
    for r in con.execute("SELECT media_id FROM posts"):
        m = ig.insights(r["media_id"])
        db.add_insights(con, r["media_id"], m)
        print(r["media_id"], m)


def cmd_report(a, niche, con):
    rows = db.performance_rows(con)
    plan = learn.plan_next(rows, epsilon=0)
    print(json.dumps({"next_hook_style": plan["hook_style"], "next_hour": plan["hour"], **plan["evidence"]}, indent=2))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="igagent", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--niche", help="path to niche.json (default: repo niche.json)")
    ap.add_argument("--db", default=str(ROOT / "data" / "agent.db"))
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("trends"); t.add_argument("-n", type=int, default=15)
    d = sp.add_parser("draft"); d.add_argument("--topic"); d.add_argument("--music")
    sp.add_parser("list")
    p = sp.add_parser("approve"); p.add_argument("id", type=int); p.add_argument("--dry-run", action="store_true")
    r = sp.add_parser("reject"); r.add_argument("id", type=int)
    sp.add_parser("insights"); sp.add_parser("report")
    a = ap.parse_args(argv)
    niche, con = load_niche(a.niche), db.connect(a.db)
    globals()[f"cmd_{a.cmd}"](a, niche, con)


if __name__ == "__main__":
    main()
