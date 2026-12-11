"""Instagram image engine (gallery-dl). No UI code in here."""
import io
import logging
import os
import re
import threading
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

import core
import errorlog

MAX_IMAGE = 25 * 1024 * 1024
MAX_VIDEO = 700 * 1024 * 1024
VIDEO_HEADERS = {"User-Agent": "Mozilla/5.0"}
EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
_lock = threading.Lock()  # gallery-dl keeps its settings in one global place


POST_PATH = (r"^/(?:share/(?:(?:p|tv|reels?)/)?|(?:[^/]+/)?(?:p|tv|reels?)/)"
             r"[A-Za-z0-9_-]+/?$")
# a user's current stories, one story, or a highlight (never "stories/me")
STORY_PATH = r"^/stories/(?:highlights/\d+|(?!me/?$)[A-Za-z0-9._]+(?:/\d+)?)/?$"


def is_story_link(url):
    return (core.detect_site(url) == "Instagram"
            and bool(re.match(STORY_PATH, urlparse(url).path)))


def is_post_link(url):
    """True for a single Instagram post, reel, share link, story or highlight."""
    if core.detect_site(url) != "Instagram":
        return False
    return bool(re.match(POST_PATH, urlparse(url).path)) or is_story_link(url)


def _image_type(data):
    try:
        with Image.open(io.BytesIO(data)) as picture:
            kind = picture.format
            picture.verify()
    except Exception:
        return None
    return EXTENSIONS.get(kind)


def _read_limited(session, url):
    with session.get(url, stream=True, timeout=30) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_IMAGE:
                raise RuntimeError("An image is too large.")
    return bytes(data)


def _list_images_once(url, browser=None, cookie_file=None, on_progress=None,
                      cancelled=None):
    """List a post's images, recording the real error if it fails."""
    log = errorlog.Collector()
    logging.getLogger().addHandler(log)
    try:
        return _list_images(url, browser, cookie_file, on_progress, cancelled, log)
    except Exception as e:
        errorlog.record("list Instagram images", url, "cookies.txt file" if cookie_file
                        else browser or "none", e, log.lines)
        raise
    finally:
        logging.getLogger().removeHandler(log)


def _list_images(url, browser, cookie_file, on_progress, cancelled, log):
    """Return (images, failed_count) for one post. Videos in the post are skipped."""
    from gallery_dl import config, extractor

    with _lock:
        config.clear()
        base = ("extractor", "instagram")
        config.set(base, "videos", "merged")  # one file with sound, not split streams
        config.set(base, "audio", False)
        config.set(base, "previews", True)  # a picture for each video
        config.set(("extractor",), "timeout", 30)
        config.set(("extractor",), "retries", 2)
        if cookie_file:
            config.set(("extractor",), "cookies", str(cookie_file))
        elif browser:
            config.set(("extractor",), "cookies", [browser.lower()])
        job = extractor.find(url)
        if job is None or job.category != "instagram":
            raise RuntimeError("Unsupported URL")

        # note whether each entry is a video while the extractor is paused on it
        found = [(m[1], m[2], bool(m[2].get("video_url")) and m[1] == m[2]["video_url"])
                 for m in job if m[0] == 3]
        items, failed, waiting = [], 0, None
        for index, (link, meta, is_video) in enumerate(found, 1):
            if cancelled and cancelled():
                break
            if on_progress:
                on_progress(index, len(found))
            name = {"username": meta.get("username") or "instagram",
                    "code": (meta.get("type") if meta.get("type") in ("story", "highlight")
                             else None) or (meta.get("post_shortcode")
                             or meta.get("shortcode")
                             or (f"story{meta['post_id']}" if meta.get("post_id")
                                 else "post"))}
            if is_video:
                waiting = {"kind": "video", "url": link, "ext": "mp4", "thumb": None,
                           "number": meta.get("num") or index, "session": job.session,
                           **name}
                waiting["_meta"] = meta
                items.append(waiting)
                continue
            try:
                data = _read_limited(job.session, link)
                ext = _image_type(data)
                if not ext:
                    raise RuntimeError("Not an image")
            except Exception as e:
                log.add(f"image {index} failed: {type(e).__name__}: {e}")
                if not (waiting and waiting["_meta"] is meta):
                    failed += 1  # a missing video picture is not a failure
                continue
            if waiting and waiting["_meta"] is meta:  # the picture belonging to a video
                waiting["thumb"] = data
                waiting = None
                continue
            items.append({"kind": "image", "data": data, "ext": ext,
                          "number": meta.get("num") or index, **name})
    for item in items:
        item.pop("_meta", None)
    if not items:
        if failed:
            raise RuntimeError("Network problem: the images could not be loaded.")
        raise RuntimeError("no images")
    return items, failed


def file_name(image):
    stem = f"{image['username']}_{image['code']}_{int(image['number']):02}"
    return re.sub(r"[^A-Za-z0-9._-]", "_", stem)[:120] + "." + image["ext"]


def save_images(images, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for image in images:
        target = core.unique_path(folder / file_name(image))
        target.write_bytes(image["data"])
        saved.append(target)
    return saved


def save_video(item, folder, session=None):
    """Stream one video to disk. Only keeps the file if it really is an MP4."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = core.unique_path(folder / file_name(item))
    part = target.with_name("." + target.name + ".part")
    session = item.get("session") or session
    if session is None:
        import requests
        session = requests.Session()
    try:
        with session.get(item["url"], headers=VIDEO_HEADERS, stream=True,
                         timeout=30) as response:
            response.raise_for_status()
            size, first = 0, b""
            with open(part, "wb") as out:
                for chunk in response.iter_content(262144):
                    if not first:
                        first = chunk[:12]
                        if b"ftyp" not in first:
                            raise RuntimeError("The link did not return a video.")
                    size += len(chunk)
                    if size > MAX_VIDEO:
                        raise RuntimeError("The video is too large.")
                    out.write(chunk)
        if not size:
            raise RuntimeError("The video was empty.")
        os.replace(part, target)
    finally:
        if part.exists():
            part.unlink(missing_ok=True)
    return target


def save_items(items, base):
    """Save photos to Images and videos to Videos. Returns (saved, error messages)."""
    saved, errors = [], []
    for item in items:
        try:
            if item["kind"] == "video":
                saved.append(save_video(item, core.kind_folder(base, "MP4")))
            else:
                saved.extend(save_images([item], core.kind_folder(base, "IMAGE")))
        except Exception as e:
            errors.append(core.friendly_error(e) if not isinstance(e, OSError)
                          else f"Could not save: {e}"[:140])
    return saved, errors


def friendly_error(err):
    low = f"{type(err).__name__} {err}".lower()
    if any(k in low for k in ("could not copy", "permission", "cookies database", "dpapi", "decrypt")):
        return core.friendly_error(RuntimeError("could not copy cookies"))
    if any(k in low for k in ("proxyerror", "getaddrinfo", "timed out", "connectionerror",
                              "nameresolution")):
        return "Network problem. Check your internet and retry."
    if "no images" in low:
        return ("Nothing to download was found. A story may have expired "
                "(stories last 24 hours), or it may be private.")
    if any(k in low for k in ("login", "authrequired", "authentication", "authorization",
                              "401", "403", "challenge", "redirect to home")):
        return ("Instagram wants a sign-in. Sign in to Instagram in Firefox, "
                "choose Firefox under Sign-in, then try again.")
    if "429" in low:
        return "Instagram is limiting requests. Wait a while before trying again."
    if "notfound" in low or "404" in low:
        return "Not found. It may be private, removed, or the story has expired."
    return core.friendly_error(err)


def list_images(url, browser=None, cookie_file=None, on_progress=None, cancelled=None):
    return core.with_cookie_fallback(
        None if cookie_file else browser,
        lambda b: _list_images_once(url, b, cookie_file, on_progress, cancelled))[0]
