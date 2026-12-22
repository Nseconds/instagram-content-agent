"""Official Instagram Graph API client (Instagram API with Instagram Login).

Publishing a Reel takes three steps:
  1. POST /{ig-user-id}/media  media_type=REELS, upload_type=resumable, caption
     -> container id + upload URI
  2. POST the video bytes to rupload.facebook.com (no public hosting needed)
  3. poll the container until status_code == FINISHED, then
     POST /{ig-user-id}/media_publish creation_id=<container>
Insights: GET /{media-id}/insights?metric=views,reach,likes,comments,saved,shares

Needs IG_USER_ID and IG_ACCESS_TOKEN (a long-lived token from a Meta app with
instagram_business_basic + instagram_business_content_publish +
instagram_business_manage_insights). The account must be a Professional
(Business or Creator) account. Nothing here logs in with a password.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import requests

API_VERSION = os.getenv("IG_API_VERSION", "v23.0")
GRAPH = f"https://graph.instagram.com/{API_VERSION}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{API_VERSION}"
METRICS = ["views", "reach", "likes", "comments", "saved", "shares"]


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, user_id: str | None = None, token: str | None = None, session: requests.Session | None = None):
        self.user_id = user_id or os.getenv("IG_USER_ID")
        self.token = token or os.getenv("IG_ACCESS_TOKEN")
        if not (self.user_id and self.token):
            raise InstagramError("Set IG_USER_ID and IG_ACCESS_TOKEN (see README: Instagram setup).")
        self.s = session or requests.Session()

    def _check(self, r: requests.Response) -> dict:
        try:
            data = r.json()
        except ValueError:
            data = {}
        if not r.ok or "error" in data:
            msg = data.get("error", {}).get("message") if isinstance(data.get("error"), dict) else r.text[:300]
            raise InstagramError(f"Instagram API {r.status_code}: {msg}")
        return data

    def create_reel_container(self, caption: str, share_to_feed: bool = True) -> tuple[str, str]:
        d = self._check(self.s.post(f"{GRAPH}/{self.user_id}/media", data={
            "media_type": "REELS", "upload_type": "resumable", "caption": caption,
            "share_to_feed": str(share_to_feed).lower(), "access_token": self.token}, timeout=60))
        return d["id"], d.get("uri") or f"{RUPLOAD}/{d['id']}"

    def upload_video(self, uri: str, video: Path) -> None:
        data = video.read_bytes()
        self._check(self.s.post(uri, data=data, headers={
            "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(data))}, timeout=600))

    def wait_until_ready(self, container_id: str, timeout_s: int = 300, poll_s: int = 5) -> None:
        end = time.time() + timeout_s
        while True:
            d = self._check(self.s.get(f"{GRAPH}/{container_id}", params={"fields": "status_code,status", "access_token": self.token}, timeout=30))
            code = d.get("status_code")
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise InstagramError(f"Container {container_id} failed: {d.get('status')}")
            if time.time() > end:
                raise InstagramError(f"Container {container_id} not ready after {timeout_s}s (last: {code})")
            time.sleep(poll_s)

    def publish(self, container_id: str) -> str:
        d = self._check(self.s.post(f"{GRAPH}/{self.user_id}/media_publish", data={"creation_id": container_id, "access_token": self.token}, timeout=60))
        return d["id"]

    def permalink(self, media_id: str) -> str | None:
        d = self._check(self.s.get(f"{GRAPH}/{media_id}", params={"fields": "permalink", "access_token": self.token}, timeout=30))
        return d.get("permalink")

    def post_reel(self, video: Path, caption: str, poll_s: int = 5) -> tuple[str, str | None]:
        container, uri = self.create_reel_container(caption)
        self.upload_video(uri, video)
        self.wait_until_ready(container, poll_s=poll_s)
        media_id = self.publish(container)
        return media_id, self.permalink(media_id)

    def insights(self, media_id: str) -> dict:
        d = self._check(self.s.get(f"{GRAPH}/{media_id}/insights", params={"metric": ",".join(METRICS), "access_token": self.token}, timeout=30))
        return {m["name"]: (m.get("values") or [{}])[0].get("value", 0) for m in d.get("data", [])}
