"""Hashtag mix: core / growth / long-tail pools, avoiding tags used in recent posts.

The 40/40/20 pool strategy and the "avoid the last 5 posts' tags" rule are
adapted from alsk1992/instagram-ai-agent (MIT licence), content/hashtags.py.
"""
from __future__ import annotations

import random


def build_hashtags(pools: dict, per_post: int = 10, recent: set[str] | None = None, seed: int | None = None) -> list[str]:
    rnd = random.Random(seed)
    recent = {t.lower().lstrip("#") for t in (recent or set())}
    n_core = max(1, round(per_post * 0.4))
    n_growth = max(1, round(per_post * 0.4))
    n_long = max(0, per_post - n_core - n_growth)

    def pick(pool: list[str], k: int) -> list[str]:
        pool = [t.lower().lstrip("#") for t in pool]
        fresh = [t for t in pool if t not in recent]
        source = fresh if len(fresh) >= k else pool
        rnd.shuffle(source)
        return source[:k]

    chosen = pick(pools.get("core", []), n_core) + pick(pools.get("growth", []), n_growth) + pick(pools.get("long_tail", []), n_long)
    out: list[str] = []
    for t in chosen:
        if t and t not in out:
            out.append(t)
    if len(out) < per_post:  # backfill from all pools
        rest = [t.lower().lstrip("#") for p in pools.values() for t in p]
        rnd.shuffle(rest)
        out += [t for t in dict.fromkeys(rest) if t not in out][: per_post - len(out)]
    return out[:per_post]


def format_hashtags(tags: list[str]) -> str:
    return " ".join("#" + t for t in tags)
