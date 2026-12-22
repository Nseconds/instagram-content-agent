import json
from unittest.mock import MagicMock

import pytest

from igagent import db, learn, script
from igagent.cli import caption_for
from igagent.hashtags import build_hashtags
from igagent.instagram import Instagram, InstagramError
from igagent.trends import collect

POOLS = {"core": ["ai", "ml", "tech"], "growth": ["chatgpt", "coding", "python"], "long_tail": ["mlengineer", "learnai"]}


def test_hashtags_mix_avoids_recent_and_dupes():
    tags = build_hashtags(POOLS, per_post=6, recent={"ai"}, seed=1)
    assert len(tags) == 6 and len(set(tags)) == 6
    assert "ai" not in tags  # fresh core tags were available


def test_caption_respects_limits():
    cap = caption_for({"caption": "x" * 3000, "cta": "save"}, ["a"] * 40)
    assert len(cap) <= 2200


def test_llm_output_is_validated_and_template_is_fallback(monkeypatch):
    assert script.validate('not json') is None
    assert script.validate('{"hook": "h", "beats": ["a"], "caption": "c"}') is None  # too few beats
    ok = script.validate('Sure! {"hook": "h", "beats": ["a","b","c","d","e","f"], "caption": "c"}')
    assert ok["beats"] == ["a", "b", "c", "d", "e"] and ok["cta"]
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    assert script.write("topic", "question", "niche")["source"] == "template"


def test_bandit_tries_everything_then_exploits():
    assert learn.plan_next([], seed=0)["hook_style"] == learn.HOOK_STYLES[0]
    rows = [{"hook_style": h, "hour": 9, "metrics": {"reach": 100, "likes": 50 if h == "myth_vs_fact" else 5}} for h in learn.HOOK_STYLES]
    assert learn.plan_next(rows, epsilon=0)["hook_style"] == "myth_vs_fact"


def test_engagement_weights_saves_and_shares():
    assert learn.engagement({"reach": 10, "saved": 1}) > learn.engagement({"reach": 10, "likes": 1})


def test_db_roundtrip_and_performance():
    con = db.connect(":memory:")
    did = db.add_draft(con, "t", "question", {"hook": "h", "beats": [], "caption": "c"})
    db.add_post(con, "m1", did, 19, None)
    db.add_insights(con, "m1", {"reach": 10, "likes": 2})
    rows = db.performance_rows(con)
    assert rows[0]["hook_style"] == "question" and rows[0]["metrics"]["likes"] == 2


def test_trends_skip_dead_sources_and_filter(monkeypatch):
    import igagent.trends as t
    monkeypatch.setattr(t, "reddit", lambda s, n=10: [{"title": "New AI agent tool", "score": 5, "source": "r"},
                                                      {"title": "Cat pictures", "score": 9, "source": "r"}])
    monkeypatch.setattr(t, "hackernews", lambda q, n=10: (_ for _ in ()).throw(ConnectionError()))
    out = collect({"subreddits": ["x"], "hn_queries": ["AI"], "keywords": ["ai"]})
    assert [o["title"] for o in out] == ["New AI agent tool"]


def _resp(payload, ok=True, status=200):
    r = MagicMock(ok=ok, status_code=status)
    r.json.return_value = payload
    return r


def test_post_reel_runs_the_official_three_step_flow(tmp_path):
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"0" * 10)
    s = MagicMock()
    s.post.side_effect = [_resp({"id": "C1", "uri": "https://rupload.facebook.com/x/C1"}), _resp({"success": True}), _resp({"id": "M1"})]
    s.get.side_effect = [_resp({"status_code": "IN_PROGRESS"}), _resp({"status_code": "FINISHED"}), _resp({"permalink": "https://instagram.com/reel/abc"})]
    media, link = Instagram("123", "tok", session=s).post_reel(video, "hi", poll_s=0)
    assert (media, link) == ("M1", "https://instagram.com/reel/abc")
    create, upload, publish = s.post.call_args_list
    assert create.kwargs["data"]["media_type"] == "REELS" and create.kwargs["data"]["upload_type"] == "resumable"
    assert upload.kwargs["headers"]["file_size"] == "10"
    assert publish.kwargs["data"]["creation_id"] == "C1"


def test_api_errors_are_raised(tmp_path):
    s = MagicMock()
    s.post.return_value = _resp({"error": {"message": "Invalid token"}}, ok=False, status=400)
    with pytest.raises(InstagramError, match="Invalid token"):
        Instagram("1", "t", session=s).create_reel_container("c")


def test_needs_credentials(monkeypatch):
    monkeypatch.delenv("IG_USER_ID", raising=False)
    monkeypatch.delenv("IG_ACCESS_TOKEN", raising=False)
    with pytest.raises(InstagramError):
        Instagram()
