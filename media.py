"""Import a single public YouTube video and generate local, timed narration."""

import io
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from typing import Literal

Voice = Literal["Original", "Samantha", "Daniel", "Karen", "Moira", "Aman", "Fred"]


class MediaError(Exception):
    pass


def youtube_url(raw):
    raw = raw.strip()
    invalid = MediaError("Paste a YouTube video, Shorts or youtu.be link.")
    try:
        url = urlsplit(raw if "://" in raw else "https://" + raw)
    except ValueError:
        raise invalid
    if url.scheme not in ("http", "https") or url.username is not None:
        raise invalid
    path = url.path.strip("/").split("/")
    if url.hostname == "youtu.be" and len(path) == 1:
        key = path[0]
    elif url.hostname in (
        "www.youtube.com",
        "youtube.com",
        "m.youtube.com",
        "music.youtube.com",
    ):
        if path == ["watch"]:
            key = parse_qs(url.query).get("v", [""])[0]
        elif len(path) == 2 and path[0] in ("shorts", "live", "embed"):
            key = path[1]
        else:
            raise invalid
    else:
        raise invalid
    if not re.fullmatch("[A-Za-z0-9_-]{11}", key):
        raise invalid
    return "https://www.youtube.com/watch?v=" + key


def download_youtube(folder, url):
    # Reconstruct the URL from the ID. Never pass arbitrary URLs or playlists.
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-playlist",
        "--js-runtimes",
        "node",
        "--no-progress",
        "--socket-timeout",
        "15",
        "--retries",
        "2",
        "--extractor-retries",
        "1",
        "--match-filter",
        "!is_live & duration <= 7200",
        "--max-filesize",
        str(4 * 1024**3),
        "-f",
        "bv[height<=1080][vcodec^=avc1]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv[height<=1080]+ba/b[height<=1080]",
        "--print",
        "after_move:title",
        "--no-simulate",
        "-o",
        str(folder / "source.%(ext)s"),
        youtube_url(url),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        raise MediaError(
            "YouTube import timed out. Try a smaller video or choose a local file."
        )
    paths = [
        p
        for p in folder.glob("source.*")
        if p.suffix in {".mkv", ".mp4", ".webm", ".mov"}
    ]
    if result.returncode or len(paths) != 1:
        if "sign in" in result.stderr.lower():
            raise MediaError(
                "YouTube requires sign-in for this request. Choose a local copy of your video instead."
            )
        if not result.returncode:
            raise MediaError("Use a completed video up to two hours and 4 GB.")
        raise MediaError(
            "Could not import this public video. Check the link and connection, or choose a local file. YouTube may restrict downloads."
        )
    if paths[0].stat().st_size > 4 * 1024**3:
        raise MediaError("Maximum file size is 4 GB.")
    paths[0].rename(folder / "original")
    return result.stdout.strip()[:200] or "YouTube video"


def phrases(edit):
    groups = []
    for line in sorted(edit.lines, key=lambda c: c.start):
        a, b = max(edit.start, line.start), min(edit.end, line.end)
        text = " ".join(line.text.replace("[", "").replace("]", "").split())
        if not text or b <= a:
            continue
        if (
            groups
            and a - groups[-1][1] < 0.65
            and b - groups[-1][0] < 7
            and groups[-1][2][-1] not in ".?!"
        ):
            groups[-1][1] = max(b, groups[-1][1])
            groups[-1][2] += " " + text
        else:
            groups.append([a, b, text])
    return groups


def narration(edit):
    # Keep silence between phrases and fit each spoken sentence to its time slot.
    groups = phrases(edit)
    if not groups:
        raise MediaError("Add caption text to narrate, or select Original audio.")
    rate = 24000
    raw = bytearray(round((edit.end - edit.start) * rate) * 2)
    with tempfile.TemporaryDirectory() as tmp:
        textfile = Path(tmp) / "text.txt"
        speech = Path(tmp) / "voice.aiff"
        for i, (a, b, text) in enumerate(groups):
            textfile.write_text(text)
            speech.unlink(missing_ok=True)
            subprocess.run(
                ["say", "-v", edit.voice, "-f", textfile, "-o", speech],
                check=True,
                timeout=30,
            )
            duration = float(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-show_entries",
                        "format=duration",
                        "-of",
                        "csv=p=0",
                        speech,
                    ]
                )
            )
            stop = min(groups[i + 1][0] if i + 1 < len(groups) else edit.end, b + 0.25)
            if stop <= a:
                continue
            speed = max(1, duration / (stop - a))
            if speed > 3:
                raise MediaError(
                    "Too much text for the available time. Shorten captions near "
                    + str(round(a, 1))
                    + " seconds."
                )
            pcm = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    speech,
                    "-af",
                    f"atempo={speed}",
                    "-ar",
                    str(rate),
                    "-ac",
                    "1",
                    "-f",
                    "s16le",
                    "pipe:1",
                ]
            )
            offset = round((a - edit.start) * rate) * 2
            chunk = pcm[: round((stop - a) * rate) * 2]
            raw[offset : offset + len(chunk)] = chunk
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", ""))
        wav.writeframes(raw)
    return buf.getvalue()
