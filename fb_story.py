"""Experimental Facebook story photo reader. No UI code in here.

Facebook has no public API for stories and changes its pages often, so this reads
the story page the way a browser would and looks for photo addresses inside it.
If Facebook changes its page, it can stop working. Failures save a report of what
the page contained (never cookies or page text) so the reader can be adjusted.
"""
import http.cookiejar
import io
import json
import re
from urllib.parse import urlparse

import requests
from PIL import Image

import core
import errorlog
import ig_images

STORY_PATH = r"^/stories/\d+(?:/[A-Za-z0-9_=%-]+)?/?$"
PHOTO = re.compile(r'"photo_image"\s*:\s*\{[^{}]*?"uri"\s*:\s*"((?:[^"\\]|\\.)*)"')
VIDEO = re.compile(r'"(playable_url(?:_quality_hd)?)"\s*:\s*"((?:[^"\\]|\\.)*)"')
MAX_PAGE = 12 * 1024 * 1024
SCHEMES = ("https://",)  # Facebook serves photos over https only
HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}
FALLBACK_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


class StoryError(Exception):
    pass


def is_story_link(url):
    return (core.detect_site(url) == "Facebook"
            and bool(re.match(STORY_PATH, urlparse(url).path)))


def _unescape(raw):
    try:
        return json.loads('"' + raw + '"')
    except ValueError:
        return raw.replace("\\/", "/")


def extract_media(html):
    """Return (photo_urls, video_urls). De-duplicated, in page order. When a video
    comes in SD and HD, the HD address is kept."""
    seen, photos = set(), []
    for raw in PHOTO.findall(html):
        link = _unescape(raw)
        key = link.split("?")[0]
        if link.startswith(SCHEMES) and key not in seen:
            seen.add(key)
            photos.append(link)
    videos, last_end = [], -10_000
    for match in VIDEO.finditer(html):
        key, link = match.group(1), _unescape(match.group(2))
        if not link.startswith(SCHEMES):
            continue
        close = match.start() - last_end < 3000
        last_end = match.end()
        if key.endswith("_hd") and close and videos:
            videos[-1] = link  # the HD version of the video just before it
        elif link.split("?")[0] not in {v.split("?")[0] for v in videos}:
            videos.append(link)
    return photos, videos


def _cookie_jar(browser, cookie_file):
    if cookie_file:
        jar = http.cookiejar.MozillaCookieJar(str(cookie_file))
        jar.load(ignore_discard=True, ignore_expires=True)
        return jar
    if browser:
        from yt_dlp.cookies import extract_cookies_from_browser
        return extract_cookies_from_browser(browser.lower())
    return None


def _make_session(jar):
    """A session that looks like Chrome to Facebook (curl_cffi), else plain requests.
    Returns (page_session, plain_session). Photos and videos use the plain one."""
    plain = requests.Session()
    try:
        from curl_cffi import requests as browserlike
        page, impersonating = browserlike.Session(impersonate="chrome"), True
    except Exception:
        page, impersonating = requests.Session(), False
    if jar is not None:
        for c in jar:
            for target in (page, plain):
                try:
                    target.cookies.set(c.name, c.value, domain=c.domain or ".facebook.com",
                                       path=c.path or "/")
                except Exception:
                    pass
    return page, plain, impersonating


def _read_page(session, url, impersonating):
    headers = dict(HEADERS)
    if not impersonating:
        headers["User-Agent"] = FALLBACK_AGENT
    response = session.get(url, headers=headers, timeout=30, allow_redirects=True)
    try:
        html = response.content[:MAX_PAGE].decode("utf-8", "replace")
        return str(response.url), response.status_code, html
    finally:
        response.close()


def _list_once(url, browser, cookie_file, on_progress, cancelled):
    jar = _cookie_jar(browser, cookie_file)
    signed_in = jar is not None
    session, plain, impersonating = _make_session(jar)
    final, status, html = _read_page(session, url, impersonating)
    path = urlparse(final).path
    if "login" in path or "checkpoint" in path or status in (401, 403):
        raise StoryError(f"login required (status {status}, landed on {path[:40]})")
    if status == 404:
        raise StoryError("not found")
    photos, videos = extract_media(html)
    found = {"status": status, "final_path": path[:60], "html_bytes": len(html),
             "signed_in": signed_in, "browser_like": impersonating,
             "has_story_data": "story_bucket" in html or "StoryBucket" in html,
             "photos": len(photos), "videos": len(videos)}
    if len(html) < 4000:  # a short error page from Facebook, not a person's content
        found["page_hint"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))[:200]
    if not photos and not videos:
        if not signed_in:
            raise StoryError(f"login required (no sign-in was used, status {status})")
        raise StoryError(f"no images found: {found}")
    images, failed = [], 0
    owner = re.search(r"/stories/(\d+)", urlparse(url).path)
    code = f"story{owner.group(1)[-6:]}" if owner else "story"
    for index, link in enumerate(photos, 1):
        if cancelled and cancelled():
            break
        if on_progress:
            on_progress(index, len(photos))
        try:
            data = ig_images._read_limited(plain, link)
            ext = ig_images._image_type(data)
            if not ext:
                raise StoryError("not an image")
            with Image.open(io.BytesIO(data)) as picture:
                if min(picture.size) < 200:  # icons and avatars, not story photos
                    continue
            images.append({"kind": "image", "data": data, "ext": ext,
                           "number": len(images) + 1, "username": "facebook",
                           "code": code})
        except Exception:
            failed += 1
    for link in videos:  # listed now, downloaded only if the user selects them
        images.append({"kind": "video", "url": link, "ext": "mp4", "thumb": None,
                       "number": len(images) + 1, "username": "facebook",
                       "code": code, "session": plain})
    if not images:
        raise StoryError(f"no usable images: {found}")
    return images, failed


def list_images(url, browser=None, cookie_file=None, on_progress=None, cancelled=None):
    """List the photos in a Facebook story link. Records a report if it fails."""
    last = {}

    def attempt(b):
        last["browser"] = b
        return _list_once(url, b, cookie_file, on_progress, cancelled)

    try:
        return core.with_cookie_fallback(None if cookie_file else browser, attempt)[0]
    except Exception as e:
        errorlog.record("list Facebook story photos", url, "cookies.txt file"
                        if cookie_file else browser or "none", e)
        if (browser and not cookie_file and last.get("browser") is None
                and "login required" in str(e)):
            raise StoryError(str(e) + " [browser sign-in unreadable]") from e
        raise


def friendly_error(err):
    low = f"{type(err).__name__} {err}".lower()
    if core.cookie_read_failed(err) or "permission" in low:
        return core.friendly_error(RuntimeError("could not copy cookies"))
    if "login required" in low:
        extra = (" Your browser's sign-in could not be read (Edge and Chrome block it)."
                 if "unreadable" in low else "")
        return ("Facebook wants a sign-in for this story." + extra + " Choose Firefox or "
                "a cookies.txt file under Sign-in (a friend's story always needs one), "
                "then retry.")
    if "not found" in low:
        return "Story not found. It may have expired (stories last 24 hours)."
    if "no images found" in low or "no usable images" in low:
        return ("No photos or videos found in this story. Facebook may have changed its "
                "page. Click Copy error and send the report.")
    if any(k in low for k in ("proxyerror", "getaddrinfo", "timed out", "connection")):
        return "Network problem. Check your internet and retry."
    return core.friendly_error(err)
