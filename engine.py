"""Speech segmentation, moment selection, and video rendering."""

from functools import lru_cache
import speech, sys, os
from editorial import rank as moments
import json
import math
import subprocess
import tempfile
from PIL import Image
import io

SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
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
    records, centers = [], []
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
        words = []
        for seg in segments:
            update(f"Transcribing · {int(100*(offset+seg.start)/length)}%")
            words.extend(seg.words or [])
        records.extend(
            speech.evidence(
                words, np.frombuffer(raw, dtype=np.float32), offset, length, centers
            )
        )
    return speech.suggestions(speech.cues(records))


def caption_image(text, width, height, style):
    from finishing import artwork

    im = Image.open(io.BytesIO(artwork(width, height, style, text)))
    output = io.BytesIO()
    im.crop((0, 12, width, 204)).save(output, format="PNG")
    return output.getvalue()


@lru_cache(maxsize=1)
def hardware_available():
    if sys.platform != "darwin" or os.environ.get("CLIPFORGE_CPU") == "1":
        return False
    return (
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=1080x1920:d=0.1",
                "-c:v",
                "h264_videotoolbox",
                "-allow_sw",
                "0",
                "-b:v",
                "14M",
                "-f",
                "null",
                "-",
            ],
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


def render(path, out, edit, track=None, analysis=None, source_lines=None, clip=None):
    from fractions import Fraction
    import framing, finishing, typography
    from editorial import terms

    w, h = SIZES[edit.ratio]
    length = edit.end - edit.start
    if analysis is None:
        aspect, fps, audio = framing.stream_info(path)
        analysis = dict(aspect=aspect, fps=fps, audio=audio, frames=[])
    clip = clip or {}
    profile = clip.get("category", "General")
    style = clip.get("style", "Viral") if edit.style == "Auto" else edit.style
    graph, zone, report = framing.camera(analysis, edit, w, h, profile)
    report["sourceAspect"] = analysis["aspect"]
    custom = getattr(edit, "design", None) and style not in ("Meme", "Off")
    strip = typography.HEIGHT if custom else finishing.STRIP
    if custom:
        zone = edit.zone / 100
    rate = analysis["fps"]
    fps = float(Fraction(rate))
    cuts = finishing.pauses(source_lines or [], edit, profile, fps)
    cuts = finishing.merge_cuts(edit, cuts, fps)
    duration = length - sum(b - a for a, b in cuts)
    if duration < 0.2:
        raise ValueError("Restore a section before exporting.")
    report.update(
        removed=round(length - duration, 2), style=style, zone=round(zone * 100)
    )
    if (
        clip.get("manual")
        or not clip
        or abs(edit.start - clip["start"]) > 0.2
        or abs(edit.end - clip["end"]) > 0.3
    ):
        report["warnings"].append(
            "Manual range. Check opening, conclusion and context."
        )
    if any(c.start < edit.start - 0.15 or c.end > edit.end + 0.15 for c in edit.lines):
        report["warnings"].append(
            "A caption crosses a trim point. Check first and last words."
        )
    if any(w.confidence < 0.55 for c in edit.lines for w in c.words) and not (
        edit.style == "Meme" and edit.meme.strip()
    ):
        report["warnings"].append(
            "Low-confidence words. Verify spelling, names and numbers."
        )
    if any(
        c.end - c.start < 0.12 or (not custom and len(c.text) > 46) for c in edit.lines
    ):
        report["warnings"].append("Check short or crowded captions for readability.")
    if any(x.end > y.start + 0.04 for x, y in zip(edit.lines, edit.lines[1:])):
        report["warnings"].append("Overlapping captions require review.")
    fixed = style == "Meme" and bool(edit.meme.strip())
    if edit.style != "Off" and not edit.lines and not fixed:
        report["warnings"].append("No captions in this range.")
    cmd = [*FF, "-ss", str(edit.start), "-t", str(length), "-i", path]
    if track:
        cmd += ["-i", track]
    burn = style != "Off" and (bool(edit.lines) or fixed)
    filters = [f"[0:v:0]setpts=PTS-STARTPTS,fps={rate},{graph},setsar=1[base]"]
    video = "base"
    if burn:
        cmd += [
            "-f",
            "image2pipe",
            "-framerate",
            "24",
            "-vcodec",
            "png",
            "-i",
            "pipe:0",
        ]
        filters.append(
            f"[base][{2 if track else 1}:v]overlay=0:H*{zone}-{strip//2}[subbed]"
        )
        video = "subbed"
    if cuts:
        expr = "+".join(f"gte(t,{a})*lt(t,{b})" for a, b in cuts)
        filters.append(f"[{video}]select='not({expr})',setpts=N/({rate}*TB)[cut]")
        video = "cut"
    heading = getattr(edit, "opening", None)
    if heading and heading.text.strip():
        pos = 1 + int(bool(track)) + int(burn)
        filters.append(
            f"[{video}][{pos}:v]overlay=0:H*0.215-{typography.HEIGHT//2}:enable='lt(t,{heading.seconds})'[headed]"
        )
        video = "headed"
    audio = bool(track) or analysis["audio"]
    if audio:
        filters.append(
            finishing.audio_graph(1 if track else 0, length, cuts, edit.enhance)
        )
    cmd += ["-filter_complex", ";".join(filters), "-map", f"[{video}]"]
    if audio:
        cmd += ["-map", "[sound]", "-c:a", "aac", "-b:a", "192k"]

    def encode(hardware):
        codec = (
            [
                "-c:v",
                "h264_videotoolbox",
                "-allow_sw",
                "0",
                "-b:v",
                "22M" if fps > 36 else "14M",
            ]
            if hardware
            else [
                "-c:v",
                "libx264",
                "-threads",
                "4",
                "-preset",
                "veryfast",
                "-crf",
                "17",
            ]
        )
        report["encoder"] = codec[1]
        command = cmd + [
            "-t",
            str(duration),
            *codec,
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            out,
        ]
        if not burn:
            subprocess.run(command, check=True)
        else:
            topics = terms(clip.get("hook", "")) & terms(clip.get("takeaway", ""))
            with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
                try:
                    frames = (
                        typography.frames(edit, w, h, style, 24)
                        if custom
                        else finishing.captions(edit, w, h, style, topics)
                    )
                    for data in frames:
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

    with tempfile.TemporaryDirectory() as tmp:
        if heading and heading.text.strip():
            filename = os.path.join(tmp, "opening.png")
            with open(filename, "wb") as title:
                title.write(typography.title_png(heading, w, h))
            index = cmd.index("-filter_complex")
            cmd[index:index] = ["-i", filename]
        hardware = hardware_available()
        try:
            encode(hardware)
            return finishing.validate(out, w, h, duration, audio, report)
        except (subprocess.CalledProcessError, ValueError):
            if not hardware:
                raise
            encode(False)
        return finishing.validate(out, w, h, duration, audio, report)
