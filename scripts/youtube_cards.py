#!/usr/bin/env python3
"""Render the channel's most-viewed videos as cards between the YOUTUBE-CARDS markers in README.md.

Views come live from the YouTube Data API, so a new video shows up on the next run once it
out-ranks an older one (YouTube's own "Popular videos" playlist can lag by days).

Env: YOUTUBE_API_KEY (required), CHANNEL_ID, MAX_VIDEOS (default 6), README_PATH (default README.md).
Pass --dry-run to print the cards instead of writing the README.
"""

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://www.googleapis.com/youtube/v3"
CARD_BASE = "https://ytcards.demolab.com/"
CARD_STYLE = {
    "lang": "en",
    "background_color": "#0d1117",
    "title_color": "#ffffff",
    "stats_color": "#dedede",
    "max_title_lines": 1,
    "width": 250,
    "border_radius": 5,
}
BEGIN, END = "<!-- BEGIN YOUTUBE-CARDS -->", "<!-- END YOUTUBE-CARDS -->"


def api_get(endpoint: str, **params) -> dict:
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    url = f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        # Don't echo the URL: it contains the API key.
        sys.exit(f"YouTube API {endpoint} failed: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")


def upload_ids(channel_id: str) -> list[str]:
    """All long-form uploads (UULF playlist excludes Shorts), falling back to every upload (UU)."""
    for prefix in ("UULF", "UU"):
        playlist, ids, page = prefix + channel_id[2:], [], None
        while True:
            params = {"part": "contentDetails", "playlistId": playlist, "maxResults": 50}
            if page:
                params["pageToken"] = page
            data = api_get("playlistItems", **params)
            ids += [item["contentDetails"]["videoId"] for item in data.get("items", [])]
            page = data.get("nextPageToken")
            if not page:
                break
        if ids:
            return ids
    sys.exit(f"No uploads found for channel {channel_id}")


def video_details(ids: list[str]) -> list[dict]:
    videos = []
    for i in range(0, len(ids), 50):
        data = api_get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i : i + 50]))
        videos += [v for v in data.get("items", []) if v["snippet"].get("liveBroadcastContent") == "none"]
    return videos


def iso_duration_seconds(duration: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def card(video: dict) -> str:
    snippet = video["snippet"]
    title = snippet["title"]
    published = datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00"))
    params = {
        "id": video["id"],
        "title": title,
        "lang": CARD_STYLE["lang"],
        "timestamp": int(published.timestamp()),
        **{k: v for k, v in CARD_STYLE.items() if k != "lang"},
        "duration": iso_duration_seconds(video["contentDetails"].get("duration", "")),
    }
    alt = title.replace("[", "\\[").replace("]", "\\]")
    tooltip = title.replace("\\", "\\\\").replace('"', '\\"')
    src = f"{CARD_BASE}?{urllib.parse.urlencode(params)}"
    return f'[![{alt}]({src} "{tooltip}")](https://www.youtube.com/watch?v={video["id"]})'


def main() -> None:
    channel_id = os.environ.get("CHANNEL_ID", "UCxtclRELEt2-HdjjTQJJBXA")
    max_videos = int(os.environ.get("MAX_VIDEOS", "6"))
    readme_path = os.environ.get("README_PATH", "README.md")

    videos = video_details(upload_ids(channel_id))
    videos.sort(key=lambda v: int(v["statistics"].get("viewCount", 0)), reverse=True)
    top = videos[:max_videos]
    for v in top:
        print(f'{int(v["statistics"].get("viewCount", 0)):>8} views  {v["snippet"]["title"]}', file=sys.stderr)

    cards = "\n".join(card(v) for v in top)
    if "--dry-run" in sys.argv:
        print(cards)
        return

    with open(readme_path, encoding="utf-8") as f:
        readme = f.read()
    if BEGIN not in readme or END not in readme:
        sys.exit(f"{readme_path} is missing the {BEGIN} / {END} markers")
    start = readme.index(BEGIN) + len(BEGIN)
    end = readme.index(END, start)
    updated = f"{readme[:start]}\n{cards}\n{readme[end:]}"
    if updated != readme:
        with open(readme_path, "w", encoding="utf-8") as f:
            f.write(updated)
        print("README updated", file=sys.stderr)
    else:
        print("README already up to date", file=sys.stderr)


if __name__ == "__main__":
    main()
