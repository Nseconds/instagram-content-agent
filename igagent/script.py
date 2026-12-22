"""Write a Reel script for a trend: hook, 5 short beats, caption, call to action.

Uses Gemini (GEMINI_API_KEY) or a local Ollama model (OLLAMA_MODEL) when
available; otherwise a template, so the pipeline always produces a draft.
The LLM output is validated; anything malformed falls back to the template.
"""
from __future__ import annotations

import json
import os
import re

import requests

HOOK_GUIDE = {
    "question": "Open with a direct question the viewer wants answered.",
    "bold_claim": "Open with a short, bold (but true) claim.",
    "number_list": "Open with 'N things about ...' and deliver exactly that list.",
    "myth_vs_fact": "Open with a common myth, then correct it.",
    "before_after": "Open by contrasting how things were vs how they are now.",
}

PROMPT = """You write scripts for 20-30 second Instagram Reels for a page about {niche}.
Trend: "{topic}"
Hook style: {hook_style}. {guide}
Rules: only say things that are generally known or clearly framed as opinion; no invented statistics.
Return JSON only, with keys:
  "hook": max 9 words,
  "beats": list of exactly 5 on-screen lines, max 12 words each,
  "caption": 1-3 sentences for the post caption,
  "cta": max 8 words asking to save, share or comment.
"""


def _gemini(prompt: str) -> str | None:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": key},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}},
                timeout=60,
            )
            if r.ok:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            continue
    return None


def _ollama(prompt: str) -> str | None:
    model = os.getenv("OLLAMA_MODEL")
    if not model:
        return None
    try:
        r = requests.post(f"{os.getenv('OLLAMA_URL', 'http://localhost:11434')}/api/generate",
                          json={"model": model, "prompt": prompt, "format": "json", "stream": False}, timeout=180)
        return r.json().get("response") if r.ok else None
    except Exception:
        return None


def validate(raw: str | None) -> dict | None:
    if not raw:
        return None
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        d = json.loads(m.group(0) if m else raw)
    except (json.JSONDecodeError, AttributeError):
        return None
    beats = d.get("beats")
    if not (isinstance(d.get("hook"), str) and isinstance(beats, list) and len(beats) >= 3 and isinstance(d.get("caption"), str)):
        return None
    return {"hook": d["hook"].strip(), "beats": [str(b).strip() for b in beats[:5]], "caption": d["caption"].strip(),
            "cta": str(d.get("cta") or "Save this for later").strip()}


def template(topic: str, hook_style: str) -> dict:
    hooks = {
        "question": f"What's really going on with {topic}?",
        "bold_claim": f"{topic} matters more than you think",
        "number_list": f"3 things to know: {topic}",
        "myth_vs_fact": f"Myth vs fact: {topic}",
        "before_after": f"{topic}: then vs now",
    }
    return {
        "hook": hooks.get(hook_style, topic),
        "beats": [f"Everyone is talking about {topic}", "Here's the short version", "Why it matters to you",
                  "What to watch next", "Follow for daily breakdowns"],
        "caption": f"Quick breakdown of {topic}. What's your take?",
        "cta": "Save this and share with a friend",
        "source": "template",
    }


def write(topic: str, hook_style: str, niche: str) -> dict:
    prompt = PROMPT.format(niche=niche, topic=topic, hook_style=hook_style, guide=HOOK_GUIDE.get(hook_style, ""))
    for name, fn in (("gemini", _gemini), ("ollama", _ollama)):
        d = validate(fn(prompt))
        if d:
            d["source"] = name
            return d
    return template(topic, hook_style)
