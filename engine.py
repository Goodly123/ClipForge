"""Speech segmentation, moment selection, and video rendering."""

from pathlib import Path
from functools import lru_cache
import io
import json
import math
import subprocess
from PIL import Image, ImageDraw, ImageFont

SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
FONT = "node_modules/@fontsource/anton/files/anton-latin-400-normal.woff2"
FF = [
    "ffmpeg",
    "-nostdin",
    "-y",
    "-loglevel",
    "error",
    "-protocol_whitelist",
    "file,pipe",
    "-format_whitelist",
    "mov,matroska,webm,avi",
]


def inspect(path):
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                *FF[5:],
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                path,
            ],
            timeout=45,
        )
    )
    video = next(
        s
        for s in info["streams"]
        if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]
    )
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    length = float(video.get("duration") or info["format"]["duration"])
    if not 0.5 <= length <= 7200:
        raise ValueError("Use a video between half a second and two hours.")
    return (
        length,
        audio is not None,
        video["codec_name"] == "h264"
        and video.get("pix_fmt") == "yuv420p"
        and "mp4" in info["format"]["format_name"]
        and (not audio or audio["codec_name"] == "aac"),
    )


@lru_cache(maxsize=1)
def model():
    from faster_whisper import WhisperModel

    return WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=4)


def transcribe(path, length, update):
    update("Loading English speech model")
    recognizer = model()
    lines = []
    for offset in range(0, math.ceil(length), 300):
        import numpy as np

        raw = subprocess.check_output(
            [
                *FF,
                "-ss",
                str(offset),
                "-i",
                path,
                "-t",
                "300",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "pipe:1",
            ]
        )
        if not raw:
            continue
        segments, _ = recognizer.transcribe(
            np.frombuffer(raw, dtype=np.float32),
            language="en",
            beam_size=3,
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        for seg in segments:
            update(f"Transcribing · {int(100*(offset+seg.start)/length)}%")
            group = []
            for word in seg.words or []:
                if group and (
                    len(group) >= 4
                    or word.start - group[-1].end > 0.6
                    or len("".join(w.word for w in group)) + len(word.word) > 24
                ):
                    cue(lines, group, offset, length)
                    group = []
                group.append(word)
            if group:
                cue(lines, group, offset, length)
    return lines


def cue(lines, words, offset, length):
    start = round(offset + words[0].start, 2)
    end = round(min(length, offset + words[-1].end), 2)
    text = "".join(w.word for w in words).strip()
    if start < end and text:
        lines.append(dict(start=start, end=end, text=text))


def moments(lines, length, target):
    """Prefer dense, self-contained passages with a question or a strong opener."""
    candidates = []
    for i, c in enumerate(lines):
        if (
            i
            and lines[i - 1]["text"][-1] not in ".!?"
            and c["start"] - lines[i - 1]["end"] < 0.55
            and i % 5
        ):
            continue
        group = []
        for j in range(i, len(lines)):
            line = lines[j]
            if line["end"] - c["start"] > target * 1.24 and group:
                break
            group.append(line)
            if line["end"] - c["start"] >= target * 0.76 and line["text"][-1] in ".!?":
                break
        end = group[-1]["end"]
        duration = end - c["start"]
        opener = " ".join(g["text"] for g in group[:3]).lower()
        score = sum(g["end"] - g["start"] for g in group) / max(duration, 1)
        score += 0.28 * any(
            k in opener
            for k in ["why", "how", "secret", "mistake", "?", "what", "never", "best"]
        )
        score += (
            0.18 * (group[-1]["text"][-1] in ".!?") - abs(duration - target) / target
        )
        candidates.append((score, max(0, c["start"] - 0.1), min(length, end + 0.18)))
    selected = []
    for _, start, end in sorted(candidates, reverse=True):
        if end - start < min(length, target) * 0.45:
            continue
        if any(min(end, b) - max(start, a) > 1 for a, b in selected):
            continue
        selected.append((start, end))
        if len(selected) == 8:
            break
    if not selected:
        selected = [
            (i, min(length, i + target)) for i in range(0, math.ceil(length), target)
        ][:8]
    return [dict(start=round(a, 2), end=round(b, 2)) for a, b in selected]


def caption_image(text, width, height, style):
    im = Image.new("RGBA", (width, height))
    if text:
        draw = ImageDraw.Draw(im)
        text = " ".join(text.upper().split())
        size = int(min(width * 0.092, height * 0.075))
        while True:
            font = ImageFont.truetype(FONT, size)
            if font.getlength(text) < width * 0.88 or size <= 10:
                break
            size -= 3
        draw.text(
            (width // 2, height // 2),
            text,
            font=font,
            anchor="mm",
            fill={"Gold": "#ffdb3d", "Bold": "white", "Mint": "#66ffc2"}[style],
            stroke_width=max(2, size // 15),
            stroke_fill="black",
        )
    output = io.BytesIO()
    im.crop((0, height // 2 - 96, width, height // 2 + 96)).save(
        output, format="PNG", compress_level=1
    )
    return output.getvalue()


def render(path, out, edit, track=None):
    w, h = SIZES[edit.ratio]
    length = edit.end - edit.start
    crop = f"scale={w}:{h}:force_original_aspect_ratio=increase:reset_sar=1,crop={w}:{h}:(iw-ow)*{edit.focus/100}:(ih-oh)/2,setsar=1,fps=30"
    cmd = [*FF, "-ss", str(edit.start), "-i", path]
    if track:
        cmd += ["-i", track]
    burn = edit.style != "Off" and edit.lines
    if burn:
        cmd += [
            "-f",
            "image2pipe",
            "-framerate",
            "10",
            "-vcodec",
            "png",
            "-i",
            "pipe:0",
            "-filter_complex",
            f"[0:v]{crop}[v];[v][{2 if track else 1}:v]overlay=0:H*0.74-96:shortest=1[out]",
            "-map",
            "[out]",
        ]
    else:
        cmd += ["-vf", crop, "-map", "0:v:0"]
    cmd += [
        "-map",
        "1:a:0" if track else "0:a:0?",
        "-t",
        str(length),
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        out,
    ]
    if not burn:
        subprocess.run(cmd, check=True)
        return
    lines = sorted(edit.lines, key=lambda c: c.start)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            previous = None
            index = 0
            for frame in range(math.ceil(length * 10) + 2):
                time = edit.start + frame / 10
                while index < len(lines) and lines[index].end <= time:
                    index += 1
                text = (
                    lines[index].text
                    if index < len(lines) and lines[index].start <= time
                    else ""
                )
                if text != previous:
                    data = caption_image(text, w, h, edit.style)
                    previous = text
                proc.stdin.write(data)
        except BrokenPipeError:
            pass
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
        if proc.wait():
            raise ValueError("Encoding failed")
