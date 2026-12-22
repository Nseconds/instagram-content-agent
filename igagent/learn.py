"""Learning from each post's performance.

Every published Reel gets an engagement score from its Instagram Insights:
    score = (likes + 2*comments + 3*saves + 3*shares) / max(reach, 1)
Saves and shares weigh more because they signal value, not just a scroll-past.

The agent then chooses the next hook style and posting hour with an
epsilon-greedy bandit: usually the best-scoring option so far, sometimes
(epsilon) a random one, and always untried options first, so it keeps
exploring instead of copying one lucky post forever.
"""
from __future__ import annotations

import random
from collections import defaultdict
from statistics import mean

HOOK_STYLES = ["question", "bold_claim", "number_list", "myth_vs_fact", "before_after"]
POST_HOURS = [9, 13, 19, 21]  # local time slots to test


def engagement(m: dict) -> float:
    reach = max(int(m.get("reach") or 0), 1)
    return (int(m.get("likes") or 0) + 2 * int(m.get("comments") or 0) + 3 * int(m.get("saved") or 0) + 3 * int(m.get("shares") or 0)) / reach


def summarise(rows: list[dict], key: str) -> dict[str, dict]:
    groups: dict = defaultdict(list)
    for r in rows:
        groups[r[key]].append(engagement(r["metrics"]))
    return {str(k): {"posts": len(v), "avg_score": round(mean(v), 4)} for k, v in groups.items()}


def choose(options: list, stats: dict[str, dict], epsilon: float = 0.2, rnd: random.Random | None = None):
    rnd = rnd or random.Random()
    untried = [o for o in options if str(o) not in stats]
    if untried:
        return untried[0]
    if rnd.random() < epsilon:
        return rnd.choice(options)
    return max(options, key=lambda o: stats[str(o)]["avg_score"])


def plan_next(rows: list[dict], epsilon: float = 0.2, seed: int | None = None) -> dict:
    rnd = random.Random(seed)
    hooks, hours = summarise(rows, "hook_style"), summarise(rows, "hour")
    return {
        "hook_style": choose(HOOK_STYLES, hooks, epsilon, rnd),
        "hour": choose(POST_HOURS, hours, epsilon, rnd),
        "evidence": {"hook_style": hooks, "hour": hours, "posts_measured": len(rows)},
    }
