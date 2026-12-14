"""Sample scenes once and reuse face, mouth motion and quality observations."""

import json, subprocess, math
from pathlib import Path
from fractions import Fraction
from bisect import bisect_left
import numpy as np


def stream_info(path):
    streams = json.loads(
        subprocess.check_output(
            ["ffprobe", "-loglevel", "error", "-show_streams", "-of", "json", path]
        )
    )["streams"]
    video = next(
        s
        for s in streams
        if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]
    )
    aspect = video["width"] / video["height"]
    if any(s.get("rotation", 0) % 180 for s in video.get("side_data_list", [])):
        aspect = 1 / aspect
    rate = video["avg_frame_rate"]
    if rate == "0/0" or not 12 <= float(Fraction(rate)) <= 60.01:
        rate = "30"
    return aspect, rate, any(s["codec_type"] == "audio" for s in streams)


def scan(path, length, update):
    aspect, rate, audio = stream_info(path)
    width = max(1, round(512 * min(aspect, 1)))
    height = max(1, round(width / aspect))
    hz = 3 if length < 240 else 1 if length < 1200 else 0.5
    proc = None
    helper = Path(".tools/analyze")
    if helper.is_file():
        try:
            proc = subprocess.Popen(
                [helper, str(width), str(height)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass
    frames = []
    last = None
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-threads",
        "3",
        "-i",
        path,
        "-an",
        "-vf",
        f"fps={hz}:round=up,scale={width}:{height}",
        "-pix_fmt",
        "rgba",
        "-f",
        "rawvideo",
        "-",
    ]
    size = width * height * 4
    try:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as decoder:
            while True:
                pixels = decoder.stdout.read(size)
                if len(pixels) != size:
                    break
                t = round(len(frames) / hz, 3)
                if len(frames) % 30 == 0:
                    update(
                        f"Checking camera and scenes · {min(100,int(100*t/length))}%"
                    )
                boxes = []
                if proc:
                    try:
                        proc.stdin.write(pixels)
                        proc.stdin.flush()
                        boxes = json.loads(proc.stdout.readline())
                    except (OSError, ValueError):
                        proc.kill()
                        proc.wait()
                        proc = None
                gray = (
                    np.frombuffer(pixels, np.uint8)
                    .reshape(height, width, 4)[::4, ::4, :3]
                    .mean(axis=2)
                )
                diff = float(np.abs(gray - last).mean()) if last is not None else 0
                last = gray
                mean = float(gray.mean())
                quality = (
                    0
                    if mean < 5 or mean > 252
                    else int(min(95, 30 + min(38, gray.std()) + min(27, mean * 0.55)))
                )
                frames.append(
                    dict(
                        t=t,
                        boxes=[[round(v, 4) for v in b] for b in boxes],
                        cut=diff > 48,
                        quality=quality,
                    )
                )
    finally:
        if proc:
            proc.stdin.close()
            proc.wait()
    return dict(
        aspect=aspect, fps=rate, audio=audio, frames=frames, vision=proc is not None
    )


def quality_index(data):
    ts = [s["t"] for s in data["frames"]]
    total = np.cumsum([0] + [s["quality"] for s in data["frames"]])

    def quality(a, b):
        i, j = bisect_left(ts, a), bisect_left(ts, b)
        return float(total[j] - total[i]) / (j - i) if j > i else 65

    return quality


def smooth(samples):
    # Match nearby faces across samples. A challenger must win twice before a switch.
    x = 0.5
    last = []
    points = []
    pending = 0
    missing = 0
    switches = 0
    votes = {}
    for f in samples:
        boxes = f["boxes"]
        if not boxes:
            missing += 1
            continue
        reset = f["cut"] or missing >= 4 or not points
        missing = 0

        def motion(box):
            prev = min(last, key=lambda old: abs(old[0] - box[0]), default=None)
            if prev is None or abs(prev[0] - box[0]) > 0.12 or min(box[4], prev[4]) < 0:
                return 0
            return abs(box[4] - prev[4])

        if f["cut"]:
            votes.clear()
        # Associate a voice with a screen position only after repeated lip activity
        # in the same shot. Unknown/overlapping turns fall back to visual evidence.
        speaker = f.get("speaker")
        ordered = sorted(boxes, key=lambda b: b[0])
        support = [0.0] * len(boxes)
        if speaker and len(boxes) == 2 and not reset:
            evidence = votes.setdefault(speaker, [0.0, 0.0])
            movement = [motion(b) for b in ordered]
            winner = int(np.argmax(movement))
            if abs(movement[0] - movement[1]) > 0.018:
                evidence[winner] += 1
            if abs(evidence[0] - evidence[1]) >= 3:
                support[int(np.argmax(evidence))] = 0.045

        def activity(b):
            return motion(b) + support[ordered.index(b)]

        active = max(boxes, key=lambda b: activity(b) + 0.08 * b[2] + 0.02 * b[-1])
        near = min(boxes, key=lambda b: abs(b[0] - x))
        if not reset and near is not active and abs(near[0] - x) < 0.18:
            pending = pending + 1 if activity(active) > activity(near) + 0.017 else 0
            if pending < 2:
                active = near
            else:
                pending = 0
                switches += 1
        else:
            pending = 0
        dx = active[0] - x
        if reset:
            x = active[0]
        elif abs(dx) > 0.035:
            x += min(0.15, max(-0.15, 0.6 * dx))
        if reset or abs(x - points[-1][1]) > 0.012:
            if points and f["t"] - points[-1][0] > 0.55:
                points.append([f["t"] - (0.02 if reset else 0.38), points[-1][1]])
            points.append([f["t"], round(x, 4)])
        last = boxes
    return points, switches


def path_expr(points, start, span):
    # Convert subject center to a fraction of available crop travel.
    steps = max(1, math.ceil(len(points) / 45))
    points = points[::steps]

    def pos(x):
        return round(max(0, min(1, (x - span / 2) / max(0.0001, 1 - span))), 4)

    expr = str(pos(points[0][1]))
    for (ta, xa), (tb, xb) in zip(points, points[1:]):
        delta = round(pos(xb) - pos(xa), 4)
        if delta and tb > ta:
            expr += f"+({delta})*clip((t-({ta-start:.3f}))/{tb-ta:.3f},0,1)"
    return expr


def camera(data, edit, w, h, profile):
    samples = [f for f in data.get("frames", []) if edit.start <= f["t"] < edit.end]
    turns = getattr(edit, "lines", [])
    if turns:
        samples = [
            dict(
                f,
                speaker=next(
                    (c.speaker for c in turns if c.start <= f["t"] < c.end), None
                ),
            )
            for f in samples
        ]
    tracked = [f for f in samples if f["boxes"]]
    coverage = len(tracked) / max(1, len(samples))
    span = (w / h) / data["aspect"]
    mode = edit.framing
    if edit.style == "Meme" and mode != "Wide":
        vertical = getattr(edit, "vertical", 25) / 100
        graph = f"scale={w}:{w}:force_original_aspect_ratio=increase:reset_sar=1,crop={w}:{w}:(iw-ow)*{edit.focus/100}:(ih-oh)*{vertical},pad={w}:{h}:0:(oh-ih)/2:black"
        zone = 0.585 if edit.zone == 68 else edit.zone / 100
        return graph, zone, dict(layout="Meme", tracking=0, switches=0, warnings=[])

    warnings = []
    pairs = [
        sorted(f["boxes"], key=lambda b: b[0])
        for f in tracked
        if len(f["boxes"]) == 2 and all(b[4] >= 0 for b in f["boxes"])
    ]
    points, switches = smooth(samples)
    if mode == "Auto":
        mode = "Follow"
        if (
            coverage < 0.35
            or span >= 0.98
            or any(len(f["boxes"]) > 2 for f in tracked)
            or any(
                b[2] > 0.84 * span and b[4] >= 0 for f in tracked for b in f["boxes"]
            )
        ):
            mode = "Wide"
        elif (
            len(pairs) > 0.65 * len(samples)
            and w < h
            and span < 0.8
            and profile in ("Debate", "Comedy")
            and min(p[1][0] - p[0][0] for p in pairs) > 0.2
        ):
            mode = "Duo"
        elif len(pairs) > 0.55 * len(samples) and switches == 0:
            mode = "Wide"
    if mode == "Follow" and (coverage < 0.25 or not points):
        mode = "Wide"
    if mode == "Duo" and (
        len(pairs) < max(1, len(samples) * 0.55)
        or w >= h
        or any(p[1][0] - p[0][0] < 1.2 * max(p[0][2], p[1][2]) for p in pairs)
    ):
        warnings.append(
            "Two consistent faces were unavailable for portrait split. Used full view."
        )
        mode = "Wide"
    if mode == "Follow" and len(pairs) > 0.25 * len(samples):
        warnings.append(
            "Speaker choice uses visible mouth motion. Check exchanges and reactions."
        )
    if edit.framing not in ("Manual", "Wide") and not data.get("vision"):
        warnings.append("Native subject detection unavailable. Check the full view.")
    if mode == "Follow" and switches > max(3, len(samples) / 7):
        warnings.append("Frequent speaker changes. Check the full view.")
        mode = "Wide"
    fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black"
    if mode == "Wide":
        graph = fit
    elif mode == "Duo":
        panes = []
        distance = float(np.median([p[1][0] - p[0][0] for p in pairs]))
        pane_ratio = w / (h / 2)
        crop_w = min(distance * 1.02, pane_ratio / data["aspect"])
        crop_h = crop_w * data["aspect"] / pane_ratio
        for k in [0, 1]:
            center = float(np.median([pair[k][0] for pair in pairs]))
            eye = float(np.median([pair[k][5] for pair in pairs]))
            x = min(1 - crop_w, max(0, center - crop_w / 2))
            y = min(1 - crop_h, max(0, eye - crop_h * 0.38))
            panes.append(
                f"[pane{k}]crop=iw*{crop_w}:ih*{crop_h}:iw*{x}:ih*{y},scale={w}:{h//2},setsar=1[half{k}]"
            )
        centers = [float(np.median([pair[k][0] for pair in pairs])) for k in (0, 1)]
        if any(
            abs(b[0] - centers[k]) + b[2] / 2 > crop_w / 2
            for p in pairs
            for k, b in enumerate(p)
        ):
            warnings.append("A speaker moves beyond the split crop. Review both panes.")
        graph = "split[pane0][pane1];" + ";".join(panes) + ";[half0][half1]vstack"
    else:
        expr = (
            str(edit.focus / 100)
            if mode == "Manual"
            else path_expr(points, edit.start, span)
        )
        y = 0.5
        if mode == "Follow" and span > 1:
            eye = float(np.median([b[5] for f in tracked for b in f["boxes"]]))
            y = max(0, min(1, (eye - 0.36 / span) / (1 - 1 / span)))
        graph = f"scale={w}:{h}:force_original_aspect_ratio=increase:reset_sar=1,crop={w}:{h}:'(iw-ow)*({expr})':(ih-oh)*{y}"
    zone = edit.zone / 100
    if mode == "Duo":
        zone = 0.5
    if (
        mode == "Follow"
        and span <= 1
        and any(
            b[4] >= 0 and abs(b[1] - zone) < b[3] / 2 + 0.05
            for f in tracked
            for b in f["boxes"]
        )
    ):
        zone = 0.76
        warnings.append("Check subtitle clearance around close-up faces.")
    return (
        graph,
        zone,
        dict(
            layout=mode,
            tracking=round(coverage, 2),
            switches=switches,
            warnings=warnings,
        ),
    )
