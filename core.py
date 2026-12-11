"""Download engine for Kuha (yt-dlp + FFmpeg). No UI code in here."""
import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.utils import DownloadCancelled

import errorlog

SITES = {
    "YouTube": ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
    "X": ("x.com", "twitter.com"),
    "Instagram": ("instagram.com",),
}
QUALITIES = {
    "MP4": ["Best", "1080p", "720p", "480p", "360p"],
    "MP3": ["320 kbps", "256 kbps", "192 kbps", "128 kbps"],
    "M4A": ["Best"],
}


def clean_url(text):
    url = text.strip()
    if url and "://" not in url:
        url = "https://" + url
    return url


def detect_site(url):
    """Return the site name for a supported link, otherwise None."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    for name, domains in SITES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return None


def is_playlist_only(url):
    p = urlparse(url)
    return detect_site(url) == "YouTube" and p.path.rstrip("/") == "/playlist"


def downloads_dir():
    """The user's real Downloads folder (it can be moved, so ask Windows)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            import uuid
            ident = uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le
            buf = ctypes.c_wchar_p()
            fn = ctypes.windll.shell32.SHGetKnownFolderPath
            fn.argtypes = [ctypes.c_char_p, wintypes.DWORD, wintypes.HANDLE,
                           ctypes.POINTER(ctypes.c_wchar_p)]
            if fn(ident, 0, None, ctypes.byref(buf)) == 0 and buf.value:
                path = buf.value
                ctypes.windll.ole32.CoTaskMemFree(buf)
                return Path(path)
        except Exception:
            pass
    return Path.home() / "Downloads"


def kind_folder(base, fmt):
    """Sort downloads into folders by type."""
    return Path(base) / {"MP4": "Videos", "MP3": "Music", "M4A": "Music",
                         "IMAGE": "Images"}.get(fmt, "Other")


def resource_dir():
    # PyInstaller unpacks bundled files into sys._MEIPASS
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def find_tool(name):
    """Look in the bundled bin folder first, then on PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    bundled = resource_dir() / "bin" / exe
    if bundled.is_file():
        return str(bundled)
    return shutil.which(name)


def find_ffmpeg():
    found = find_tool("ffmpeg")
    if found:
        return found
    try:  # running from source: fetched once by static-ffmpeg
        from static_ffmpeg import run
        return run.get_or_fetch_platform_executables_else_raise()[0]
    except Exception:
        return None


def find_deno():
    found = find_tool("deno")
    if found:
        return found
    try:
        import deno
        return deno.find_deno_bin()
    except Exception:
        return None


MAX_THUMBNAIL = 8 * 1024 * 1024


def summarize(info):
    """Reduce yt-dlp metadata to what the preview pane shows."""
    count, first = 1, info
    if info.get("_type") == "playlist" or info.get("entries") is not None:
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise RuntimeError("No video was found at this link.")
        count, first = len(entries), entries[0]

    def pick(*keys):
        for source in (first, info):
            for key in keys:
                if source.get(key):
                    return source[key]
        return None

    thumb = pick("thumbnail")
    if not thumb:
        thumbs = pick("thumbnails") or []
        thumb = thumbs[-1].get("url") if thumbs else None
    # "resolution" here means the short side, so vertical videos read correctly
    sizes = [min(f["height"], f.get("width") or f["height"])
             for f in (first.get("formats") or [])
             if f.get("height") and f.get("vcodec") != "none"]
    return {"title": pick("title") or "Untitled video",
            "uploader": pick("uploader", "channel", "uploader_id"),
            "duration": pick("duration"), "thumbnail_url": thumb,
            "max_resolution": max(sizes) if sizes else None, "count": count}


def _fetch_info(url, browser=None, cookie_file=None):
    """Read a link's details without downloading it. Includes thumbnail bytes."""
    opts = build_options("MP4", "Best", tempfile.gettempdir(), False, browser,
                         cookie_file, find_ffmpeg(), find_deno())
    log = errorlog.Collector()
    opts.update(socket_timeout=20, retries=2, no_warnings=False, logger=log)
    try:
        return _read_info(url, opts)
    except Exception as e:
        errorlog.record("preview", url, "cookies.txt file" if cookie_file
                        else browser or "none", e, log.lines)
        raise


def _read_info(url, opts):
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = summarize(ydl.extract_info(url, download=False))
        result["thumbnail"] = None
        link = result["thumbnail_url"]
        if link and link.startswith(("http://", "https://")):
            try:
                with ydl.urlopen(link) as response:
                    data = response.read(MAX_THUMBNAIL + 1)
                if len(data) <= MAX_THUMBNAIL:
                    result["thumbnail"] = data
            except Exception:
                pass  # the preview still works without a picture
    return result


def format_duration(seconds):
    if not seconds:
        return None
    minutes, sec = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{sec:02}" if hours else f"{minutes}:{sec:02}"


def build_options(fmt, quality, workdir, tags=True, browser=None,
                  cookie_file=None, ffmpeg=None, deno_path=None):
    opts = {
        "paths": {"home": str(workdir), "temp": str(workdir)},
        "outtmpl": {"default": "%(title).80B [%(id)s].%(ext)s"},
        "windowsfilenames": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "no_color": True,
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
    }
    post = []
    if fmt == "MP4":
        res = "res" if quality == "Best" else "res:" + quality.rstrip("p")
        # H.264 + AAC plays in the built-in Windows players
        opts["format"] = "bv*+ba/b"
        opts["format_sort"] = [res, "vcodec:h264", "acodec:aac"]
        opts["merge_output_format"] = "mp4"
        post.append({"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"})
    elif fmt in ("MP3", "M4A"):
        opts["format"] = ("ba[ext=m4a]/ba/b" if fmt == "M4A" else "ba/b")
        audio = {"key": "FFmpegExtractAudio", "preferredcodec": fmt.lower()}
        if fmt == "MP3":
            audio["preferredquality"] = quality.split()[0]
        post.append(audio)
    else:
        raise ValueError("Unknown format: " + fmt)
    if tags:
        post.append({"key": "FFmpegMetadata", "add_metadata": True})
        if fmt != "MP4":
            opts["writethumbnail"] = True
            post.insert(0, {"key": "FFmpegThumbnailsConvertor",
                            "format": "jpg", "when": "before_dl"})
            post.append({"key": "EmbedThumbnail"})
    opts["postprocessors"] = post
    if cookie_file:
        opts["cookiefile"] = str(cookie_file)
    elif browser:
        opts["cookiesfrombrowser"] = (browser.lower(),)
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    if deno_path:
        opts["js_runtimes"] = {"deno": {"path": deno_path}}
    return opts


def unique_path(path):
    """Never overwrite a file the user already has."""
    path = Path(path)
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate


def collect_results(workdir, outdir, fmt):
    ext = "." + fmt.lower()
    saved = []
    for f in sorted(Path(workdir).iterdir()):
        if f.is_file() and f.suffix.lower() == ext:
            target = unique_path(Path(outdir) / f.name)
            shutil.move(str(f), str(target))
            saved.append(target)
    return saved


def _download(url, fmt, quality, outdir, on_update, cancel, tags=True,
              browser=None, cookie_file=None):
    """Download one link. Returns the list of saved files."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found")
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    def check_cancel():
        if cancel.is_set():
            raise DownloadCancelled()

    def progress(d):
        check_cancel()
        title = d.get("info_dict", {}).get("title")
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes", 0)
            on_update(title=title, percent=min(done / total, 1) if total else None,
                      speed=d.get("speed"), eta=d.get("eta"), stage="Downloading")
        elif d["status"] == "finished":
            on_update(title=title, percent=1, stage="Processing")

    def post_progress(d):
        check_cancel()
        if d["status"] == "started":
            on_update(stage="Converting")

    # Each job works in its own temp folder, so MP3 and M4A of the same video
    # can never clash, and cancelled downloads leave nothing behind.
    with tempfile.TemporaryDirectory(prefix=".kuha-", dir=outdir,
                                     ignore_cleanup_errors=True) as work:
        opts = build_options(fmt, quality, work, tags, browser, cookie_file,
                             ffmpeg, find_deno())
        log = errorlog.Collector()
        opts.update(no_warnings=False, logger=log)
        opts["progress_hooks"] = [progress]
        opts["postprocessor_hooks"] = [post_progress]
        check_cancel()
        on_update(stage="Reading link")
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.extract_info(url, download=True)
        except Exception as e:
            if not cancel.is_set():
                errorlog.record(f"download {fmt} {quality}", url, "cookies.txt file"
                                if cookie_file else browser or "none", e, log.lines)
            raise
        check_cancel()
        saved = collect_results(work, outdir, fmt)
    if not saved:
        raise RuntimeError("No file was produced. This post may not contain a video.")
    return saved


def friendly_error(err):
    raw = str(err).replace("ERROR: ", "").strip()
    low = raw.lower()
    if "cookies database" in low and "could not find" in low:
        return "That browser's cookies were not found."
    rules = [
        (("could not copy", "permission denied", "dpapi", "decrypt"),
         "Could not read that browser's sign-in (it is locked while the browser runs). Fully close it, including the tray icon, and retry. If it still fails, use Firefox or a cookies.txt file."),
        (("login", "log in", "sign in", "cookies", "private", "empty media response",
          "rate-limit"),
         "The site wants a sign-in. Choose an option under Sign-in, then retry."),
        (("no video", "no media"), "No video was found here. For Instagram photos, open the Images page."),
        (("unsupported url",), "This kind of link is not supported."),
        (("unavailable", "removed", "http error 404"),
         "This video is unavailable or was removed."),
        (("getaddrinfo", "timed out", "connection", "network"),
         "Network problem. Check your internet and retry."),
        (("ffmpeg",), "FFmpeg problem: " + raw[:140]),
    ]
    if any(k in low for k in ("getaddrinfo", "timed out", "proxy", "connection")):
        return "Network problem. Check your internet and retry."
    for keys, message in rules:
        if any(k in low for k in keys):
            return message
    return raw.split("; please report")[0][:180] or "Download failed."


def cookie_read_failed(err):
    """True when the browser's saved sign-in could not be read (locked or encrypted)."""
    low = str(err).lower()
    return any(k in low for k in ("cookie database", "dpapi", "failed to load cookies",
                                  "cookies database", "could not copy"))


def with_cookie_fallback(browser, run):
    """Run with the browser's sign-in; if it cannot be read, try once without it.
    Public posts usually work that way. Returns (result, used_browser)."""
    try:
        return run(browser), browser
    except Exception as e:
        if browser and cookie_read_failed(e):
            return run(None), None
        raise


def fetch_info(url, browser=None, cookie_file=None):
    result, used = with_cookie_fallback(
        None if cookie_file else browser, lambda b: _fetch_info(url, b, cookie_file))
    result["signin_skipped"] = bool(browser and not cookie_file and used is None)
    return result


def download(url, fmt, quality, outdir, on_update, cancel, tags=True,
             browser=None, cookie_file=None):
    return with_cookie_fallback(
        None if cookie_file else browser,
        lambda b: _download(url, fmt, quality, outdir, on_update, cancel, tags,
                            b, cookie_file))[0]
