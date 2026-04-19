from __future__ import annotations
import re
import time
from dataclasses import dataclass, field
from typing import Protocol
import httpx
from xtrend.core.models import Post


class XSource(Protocol):
    def fetch_user_timeline(
        self, handle: str, since: int, limit: int = 50
    ) -> list[Post]: ...
    def search(self, query: str, since: int, limit: int = 50) -> list[Post]: ...


@dataclass
class MockXSource:
    posts: list[dict]

    def fetch_user_timeline(
        self, handle: str, since: int, limit: int = 50
    ) -> list[Post]:
        items = [
            Post(**p)
            for p in self.posts
            if p["author_handle"] == handle and p["posted_at"] > since
        ]
        return items[:limit]

    def search(self, query: str, since: int, limit: int = 50) -> list[Post]:
        items = [
            Post(**p)
            for p in self.posts
            if query.lower() in p["text"].lower() and p["posted_at"] > since
        ]
        return items[:limit]


_ITEM_RE = re.compile(r'<div class="timeline-item">(.*?)</div>\s*</div>', re.DOTALL)
_LINK_RE = re.compile(r'<a class="tweet-link" href="/[^/]+/status/(\d+)')
_CONTENT_RE = re.compile(r'<div class="tweet-content[^"]*">(.*?)</div>', re.DOTALL)
_LIKES_RE = re.compile(r"icon-heart[^>]*></span>\s*([\d.,KkMm]+)")
_RTS_RE = re.compile(r"icon-retweet[^>]*></span>\s*([\d.,KkMm]+)")
_TAG_RE = re.compile(r"<[^>]+>")


def _parse_count(s: str) -> int:
    s = s.replace(",", "").strip()
    if not s:
        return 0
    mult = 1
    if s[-1] in "Kk":
        mult, s = 1000, s[:-1]
    elif s[-1] in "Mm":
        mult, s = 1_000_000, s[:-1]
    try:
        return int(float(s) * mult)
    except ValueError:
        return 0


def parse_nitter_html(html: str, author_handle: str) -> list[Post]:
    out: list[Post] = []
    now = int(time.time())
    for block in _ITEM_RE.findall(html):
        m_id = _LINK_RE.search(block)
        if not m_id:
            continue
        tid = m_id.group(1)
        m_content = _CONTENT_RE.search(block)
        text = ""
        if m_content:
            text = _TAG_RE.sub("", m_content.group(1)).strip()
        likes = (
            _parse_count(_LIKES_RE.search(block).group(1))
            if _LIKES_RE.search(block)
            else 0
        )
        rts = (
            _parse_count(_RTS_RE.search(block).group(1)) if _RTS_RE.search(block) else 0
        )
        out.append(
            Post(
                id=tid,
                author_handle=author_handle,
                text=text,
                url=f"https://x.com/{author_handle}/status/{tid}",
                posted_at=now,
                fetched_at=now,
                metrics={"likes": likes, "retweets": rts},
            )
        )
    return out


@dataclass
class NitterXSource:
    instances: list[str]
    timeout_sec: int = 15
    _client: httpx.Client | None = field(default=None, repr=False)

    def _get(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout_sec, follow_redirects=True)
        return self._client

    def fetch_user_timeline(
        self, handle: str, since: int, limit: int = 50
    ) -> list[Post]:
        last_err: Exception | None = None
        for base in self.instances:
            try:
                r = self._get().get(f"{base.rstrip('/')}/{handle}")
                r.raise_for_status()
                posts = parse_nitter_html(r.text, author_handle=handle)
                posts = [p for p in posts if p.posted_at > since][:limit]
                return posts
            except Exception as e:
                last_err = e
                continue
        raise RuntimeError(f"all nitter instances failed: {last_err}")

    def search(self, query: str, since: int, limit: int = 50) -> list[Post]:
        last_err: Exception | None = None
        for base in self.instances:
            try:
                r = self._get().get(
                    f"{base.rstrip('/')}/search", params={"q": query, "f": "tweets"}
                )
                r.raise_for_status()
                return parse_nitter_html(r.text, author_handle="_search")[:limit]
            except Exception as e:
                last_err = e
                continue
        raise RuntimeError(f"all nitter instances failed: {last_err}")


@dataclass
class ApifyXSource:
    token: str
    actor: str
    max_tweets_per_run: int = 500
    timeout_sec: int = 60

    def _post(self, path: str, json: dict | None = None) -> dict:
        import httpx
        r = httpx.post(
            f"https://api.apify.com{path}",
            headers={"Authorization": f"Bearer {self.token}"},
            json=json,
            timeout=self.timeout_sec,
        )
        r.raise_for_status()
        return r.json()

    def _get(self, path: str) -> dict:
        import httpx
        r = httpx.get(
            f"https://api.apify.com{path}",
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=self.timeout_sec,
        )
        r.raise_for_status()
        return r.json()

    def fetch_user_timeline(
        self, handle: str, since: int, limit: int = 50
    ) -> list[Post]:
        run = self._post(
            f"/v2/acts/{self.actor}/runs",
            json={
                "startUrls": [f"https://x.com/{handle}"],
                "maxTweets": min(limit, self.max_tweets_per_run),
            },
        )
        run_id = run["id"]
        for _ in range(60):
            import time
            time.sleep(2)
            status = self._get(f"/v2/acts/{self.actor}/runs/{run_id}")
            if status.get("status") in {"SUCCEEDED", "FAILED"}:
                break
        if status.get("status") != "SUCCEEDED":
            raise RuntimeError(f"Apify run failed: {status}")

        now = int(time.time())
        posts: list[Post] = []
        page = self._get(f"/v2/acts/{self.actor}/runs/{run_id}/dataset/items?limit={limit}")
        for item in page.get("items", []):
            if item.get("createdAt") and item["createdAt"] < since:
                continue
            posts.append(
                Post(
                    id=str(item["id"]),
                    author_handle=handle,
                    text=item.get("text", ""),
                    url=item.get("url", f"https://x.com/{handle}/status/{item['id']}"),
                    posted_at=int(item.get("createdAt", now)),
                    fetched_at=now,
                    metrics={
                        "likes": item.get("likesCount", 0),
                        "retweets": item.get("retweetsCount", 0),
                    },
                )
            )
        return posts[:limit]

    def search(self, query: str, since: int, limit: int = 50) -> list[Post]:
        run = self._post(
            f"/v2/acts/{self.actor}/runs",
            json={
                "searchTerms": [query],
                "maxTweets": min(limit, self.max_tweets_per_run),
            },
        )
        run_id = run["id"]
        for _ in range(60):
            import time
            time.sleep(2)
            status = self._get(f"/v2/acts/{self.actor}/runs/{run_id}")
            if status.get("status") in {"SUCCEEDED", "FAILED"}:
                break
        if status.get("status") != "SUCCEEDED":
            raise RuntimeError(f"Apify run failed: {status}")

        now = int(time.time())
        posts: list[Post] = []
        page = self._get(f"/v2/acts/{self.actor}/runs/{run_id}/dataset/items?limit={limit}")
        for item in page.get("items", []):
            if item.get("createdAt") and item["createdAt"] < since:
                continue
            posts.append(
                Post(
                    id=str(item["id"]),
                    author_handle=item.get("author", {}).get("username", "unknown"),
                    text=item.get("text", ""),
                    url=item.get("url", ""),
                    posted_at=int(item.get("createdAt", now)),
                    fetched_at=now,
                    metrics={
                        "likes": item.get("likesCount", 0),
                        "retweets": item.get("retweetsCount", 0),
                    },
                )
            )
        return posts[:limit]


def build_source(cfg, mock_posts: list[dict] | None = None) -> XSource:
    if mock_posts is not None:
        return MockXSource(posts=mock_posts)
    primary = cfg.x.primary
    if primary == "nitter":
        return NitterXSource(
            instances=cfg.x.nitter.instances, timeout_sec=cfg.x.nitter.timeout_sec
        )
    if primary == "apify":
        import os

        token = os.environ.get(cfg.x.apify.token_env, "")
        if not token:
            return NitterXSource(instances=cfg.x.nitter.instances)
        return ApifyXSource(
            token=token,
            actor=cfg.x.apify.actor,
            max_tweets_per_run=cfg.x.apify.max_tweets_per_run,
        )
    raise ValueError(f"unknown x source: {primary}")
