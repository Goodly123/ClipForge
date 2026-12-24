"""Caption art, phrase-safe pause edits and decoded export checks."""

import io, json, math, re, subprocess
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from editorial import IMPACT, NUMBER, terms

ANTON = "node_modules/@fontsource/anton/files/anton-latin-400-normal.woff2"
INTER = "node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2"
LEGACY = {"Gold": "#ffdb3d", "Mint": "#66ffc2", "Bold": "white"}
STYLES = {
    "Viral": "#ffdb3d",
    "Dynamic": "#68ffbb",
    "Educational": "#ffe278",
    "Cinematic": "white",
    "Premium": "white",
    **LEGACY,
}
STRIP = 216


@lru_cache(maxsize=160)
def font(path, size):
    face = ImageFont.truetype(path, size)
    if path == INTER:
        try:
            face.set_variation_by_axes([680])
        except (OSError, ValueError, AttributeError):
            pass
    return face


def emphasis(words, topics):
    def value(w):
        text = w.lower()
        return (
            5 * bool(NUMBER.search(text))
            + 3 * bool(IMPACT.search(text))
            + 2 * bool(terms(text) & topics)
            + bool(
                re.search(
                    r"\b(?:profit|cost|revenue|price|avoid|secret|lesson|mistake|evidence|risk)\b",
                    text,
                )
            )
        )

    return (
        max(range(len(words)), key=lambda i: value(words[i]))
        if any(map(value, words))
        else -1
    )


def artwork(width, height, style, text, accent=-1, pop=0, opacity=1):
    im = Image.new("RGBA", (width, STRIP))
    if text.strip():
        clean = style in ("Premium", "Cinematic", "Educational")
        words = (text if clean else text.upper()).split()
        path = INTER if clean else ANTON
        size = int(
            min(width * (0.062 if clean else 0.093), height * 0.075)
            * (1.08 if style == "Dynamic" else 1)
        )
        size = int(size * (1 + pop))
        face = font(path, size)
        total = face.getlength(" ".join(words))
        if total > width * 0.78:
            face = font(path, max(9, int(size * width * 0.78 / total)))
        space = face.getlength(" ")
        widths = [face.getlength(w) for w in words]
        total = sum(widths) + space * (len(words) - 1)
        x = (width - total) / 2 - width * 0.025
        y = STRIP // 2
        draw = ImageDraw.Draw(im)
        alpha = round(255 * opacity)
        if clean:
            draw.rounded_rectangle(
                (x - 16, y - face.size * 0.74, x + total + 16, y + face.size * 0.74),
                radius=12,
                fill=(8, 10, 16, round(alpha * 0.78)),
            )
        for index, word in enumerate(words):
            color = LEGACY.get(style, STYLES[style] if index == accent else "white")
            draw.text(
                (x, y),
                word,
                font=face,
                anchor="lm",
                fill=color,
                stroke_width=0 if clean else max(1, face.size // 15),
                stroke_fill="black",
            )
            x += widths[index] + space
        if opacity < 1:
            im.putalpha(im.getchannel("A").point(lambda v: round(v * opacity)))
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def captions(edit, w, h, style, topics, rate=24):
    if style == "Meme" and edit.meme.strip():
        from meme import image

        png = image(edit.meme, w)
        for _ in range(math.ceil((edit.end - edit.start) * rate) + 2):
            yield png
        return
    cues = sorted(edit.lines, key=lambda c: c.start)
    previous = None
    index = 0
    for frame in range(math.ceil((edit.end - edit.start) * rate) + 2):
        t = edit.start + frame / rate
        while index < len(cues) and cues[index].end <= t:
            index += 1
        key = ("",)
        if index < len(cues) and cues[index].start <= t:
            c = cues[index]
            words = c.text.split()
            mark = (
                emphasis(words, topics)
                if style in ("Viral", "Dynamic", "Educational")
                else -1
            )
            age = t - c.start
            if mark >= 0:
                if (
                    c.words
                    and len(words) == len(c.words)
                    and all(w.text == s for w, s in zip(c.words, words))
                ):
                    age = t - c.words[mark].start
                else:
                    age -= (c.end - c.start) * mark / len(words)
                if age < 0:
                    mark = -1
            pop = 0
            if style in ("Dynamic", "Viral") and mark >= 0:
                pop = round(
                    (0.08 if style == "Dynamic" else 0.04) * max(0, 1 - age / 0.18), 2
                )
            alpha = 1
            if style == "Cinematic":
                alpha = round(min(1, 0.35 + min(t - c.start, c.end - t) * 8), 1)
            key = (c.text, mark, pop, alpha)
        if key != previous:
            if style == "Meme":
                from meme import image

                png = image(key[0], w)
            else:
                png = artwork(w, h, style, *key)
            previous = key
        yield png


def pauses(lines, edit, category, fps):
    # Only cut the middle of a measured quiet interval. No ASR token is dropped.
    if (
        not edit.tighten
        or edit.voice != "Original"
        or category in ("Story", "Comedy", "Motivation")
    ):
        return []
    cuts = []
    for line in lines:
        for word in line.get("words", []):
            quiet = word.get("quiet")
            if not quiet:
                continue
            a, b = quiet
            if a < edit.start or b > edit.end or b - a < 1.45:
                continue
            if any(c.start < b - 0.3 and c.end > a + 0.3 for c in edit.lines):
                continue
            start = math.ceil((a - edit.start + 0.25) * fps) / fps
            end = math.floor((b - edit.start - 0.3) * fps) / fps
            if end > start:
                cuts.append((start, end))
    return cuts[:18]


def audio_graph(index, duration, cuts, enhance):
    pieces = list(zip([0] + [b for a, b in cuts], [a for a, b in cuts] + [duration]))
    pieces = [(a, b) for a, b in pieces if b - a > 1e-6]
    segments = []
    if len(pieces) > 1:
        segments.append(
            f"[{index}:a:0]asplit={len(pieces)}"
            + "".join(f"[a{i}]" for i in range(len(pieces)))
        )
    for i, (start, end) in enumerate(pieces):
        label = f"a{i}" if len(pieces) > 1 else f"{index}:a:0"
        segments.append(
            f"[{label}]atrim=start={start}:end={end},asetpts=PTS-STARTPTS,afade=in:d=0.006,afade=out:st={max(0,end-start-.008)}:d=0.008[part{i}]"
        )
    output = (
        "".join(f"[part{i}]" for i in range(len(pieces)))
        + f"concat=n={len(pieces)}:v=0:a=1"
    )
    if enhance:
        output += ",highpass=f=65,afftdn=nr=6:nf=-48,acompressor=threshold=0.16:ratio=2:attack=18:release=200,deesser=i=0.12:m=0.18,loudnorm=I=-16:TP=-1.8:LRA=10,aresample=48000,alimiter=limit=0.92:level=false:latency=true"
    return ";".join(segments + [output + "[sound]"])


def validate(path, w, h, duration, has_audio, report):
    info = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", path]
        )
    )
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if (video["width"], video["height"], video["codec_name"]) != (w, h, "h264") or (
        has_audio and (not audio or audio["codec_name"] != "aac")
    ):
        raise ValueError("Invalid export streams.")
    seconds = float(video["duration"])
    if abs(seconds - duration) > 0.18:
        raise ValueError("Video duration mismatch.")
    report.update(
        duration=round(seconds, 3),
        resolution=f"{w} × {h}",
        rate=video["avg_frame_rate"],
    )
    # Ignore intentional matte bars when testing the active image.
    aspect = report.get("sourceAspect", w / h)
    picture = ""
    if report["layout"] == "Wide":
        picture = f"crop={int(min(w,h*aspect))//2*2}:{int(min(h,w/aspect))//2*2},"
    elif report["layout"] == "Meme":
        picture = f"crop={w}:{w},"
    warnings = report["warnings"]
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "info",
        "-xerror",
        "-i",
        path,
        "-vf",
        picture
        + "scale=320:-2,blackdetect=d=0.35:pix_th=0.04,freezedetect=n=-50dB:d=2.5",
    ]
    if audio:
        if (
            abs(float(audio["duration"]) - seconds) > 0.15
            or abs(float(audio["start_time"]) - float(video["start_time"])) > 0.1
        ):
            warnings.append("Audio and video timestamps differ. Check sync.")
        cmd += ["-af", "silencedetect=n=-42dB:d=2,volumedetect"]
    else:
        warnings.append("No source audio. This export is silent.")
    log = subprocess.run(
        cmd + ["-f", "null", "-"], stderr=subprocess.PIPE, text=True, check=True
    ).stderr
    for marker, label in [
        ("black_start:", "Dark interval"),
        ("freeze_start:", "Static picture"),
        ("silence_start:", "Long quiet section"),
    ]:
        match = re.search(marker + r"\s*([\d.]+)", log)
        if match:
            warnings.append(f"{label} at {float(match[1]):.1f}s. Check playback.")
    peak = re.search("max_volume: ([-.0-9]+)", log)
    if peak:
        report["peak"] = float(peak[1])
        if report["peak"] >= -0.1:
            warnings.append("Audio peaks near full scale. Check distortion.")
        if report["peak"] < -45:
            warnings.append("Audio is very quiet.")
    return report


def merge_cuts(edit, pauses, fps):
    """Convert source-time exclusions to frame-aligned offsets and union with silence."""
    duration = edit.end - edit.start
    ranges = list(pauses)
    for cut in getattr(edit, "exclude", []):
        a, b = [
            max(0, min(duration, round((t - edit.start) * fps) / fps))
            for t in (cut.start, cut.end)
        ]
        if b > a:
            ranges.append((a, b))
    result = []
    for a, b in sorted(ranges):
        if result and a <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a, b))
    return result
