"""Shared preview/export layout for grouped, word-timed captions."""

from typing import Literal
import io, math, re
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageColor
from finishing import font, INTER, ANTON, STYLES, LEGACY, emphasis

HEIGHT = 420


class Design(BaseModel):
    count: int = Field(10, ge=1, le=20)
    seconds: float = Field(5, ge=1, le=10)
    rows: int = Field(3, ge=1, le=4)
    size: int = Field(100, ge=55, le=160)
    family: Literal["Preset", "Inter", "Anton"] = "Preset"
    case: Literal["Preset", "Original", "Upper", "Lower"] = "Preset"
    highlight: Literal["Preset", "Active", "Keyword", "None"] = "Preset"
    motion: Literal["Preset", "Pop", "Fade", "Still"] = "Preset"
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    accent: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    box: str = Field("#080a10", pattern=r"^#[0-9a-fA-F]{6}$")
    opacity: int = Field(-1, ge=-1, le=100)
    stroke: int = Field(-1, ge=-1, le=10)
    offset: int = Field(0, ge=-1000, le=1000)
    align: Literal["Left", "Center", "Right"] = "Center"
    keywords: str = Field("", max_length=120)


def groups(edit):
    d = edit.design
    batch = []
    speaker = None
    for cue in sorted(edit.lines, key=lambda c: c.start):
        tokens = cue.text.split()
        exact = tokens == [w.text for w in cue.words]
        for i, text in enumerate(tokens):
            step = (cue.end - cue.start) / len(tokens)
            start, end = (
                (cue.words[i].start, cue.words[i].end)
                if exact
                else (cue.start + i * step, cue.start + (i + 1) * step)
            )
            start = max(start, edit.start)
            end = min(end, edit.end)
            if end <= start:
                continue
            if batch and (
                len(batch) >= d.count
                or end - batch[0][1] > d.seconds
                or start - batch[-1][2] > 0.55
                or speaker != cue.speaker
                or re.search(r'[.!?]["”]?$', batch[-1][0])
            ):
                yield batch
                batch = []
            speaker = cue.speaker
            batch.append((text, start, end))
    if batch:
        yield batch


def layout(tokens, path, limit, size, width, align):
    # Find the largest readable size, then balance lines at that size.
    def wrap(px, span):
        face = font(path, px)
        space = face.getlength(" ")
        rows = []
        for i, token in enumerate(tokens):
            length = face.getlength(token)
            if length > span:
                return None
            if not rows or rows[-1]["width"] + space + length > span:
                rows.append(dict(width=0, words=[]))
            row = rows[-1]
            x = row["width"] + (space if row["words"] else 0)
            row["words"].append(dict(i=i, text=token, x=x))
            row["width"] = x + length
        if len(rows) > limit or len(rows) * px * 1.4 > HEIGHT - 32:
            return None
        return rows

    lo, hi = 1, size
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if wrap(mid, width * 0.82):
            lo = mid
        else:
            hi = mid - 1
    rows = wrap(lo, width * 0.82)
    span = width * 0.82
    while span > width * 0.35:
        span -= width * 0.03
        candidate = wrap(lo, span)
        if not candidate or len(candidate) > len(rows):
            break
        rows = candidate
    for i, row in enumerate(rows):
        row["x"] = (
            width * 0.475 - row["width"] / 2
            if align == "Center"
            else width * 0.065 if align == "Left" else width * 0.885 - row["width"]
        )
        row["y"] = HEIGHT / 2 + (i - (len(rows) - 1) / 2) * lo * 1.4
    return lo, rows


def plan(edit, w, h, style):
    d = edit.design
    clean = style in ("Premium", "Cinematic", "Educational")
    family = ("Inter" if clean else "Anton") if d.family == "Preset" else d.family
    path = INTER if family == "Inter" else ANTON
    caps = ("Original" if clean else "Upper") if d.case == "Preset" else d.case
    highlight = d.highlight
    if highlight == "Preset":
        highlight = "Active" if style in ("Dynamic", "Viral", "Educational") else "None"
    motion = d.motion
    if motion == "Preset":
        motion = (
            "Pop"
            if style in ("Dynamic", "Viral")
            else "Fade" if style == "Cinematic" else "Still"
        )
    keywords = set(re.findall(r"\w+", d.keywords.lower()))
    cues = []
    for group in groups(edit):
        raw = [word for word, _, _ in group]
        tokens = [
            s.upper() if caps == "Upper" else s.lower() if caps == "Lower" else s
            for s in raw
        ]
        size, rows = layout(
            tokens,
            path,
            d.rows,
            int(min(w * (0.066 if path == INTER else 0.089), h * 0.08) * d.size / 100),
            w,
            d.align,
        )
        marks = (
            [
                i
                for i, s in enumerate(raw)
                if keywords.intersection(re.findall(r"\w+", s.lower()))
            ]
            if keywords
            else [emphasis(raw, set())]
        )
        cues.append(
            dict(
                start=group[0][1],
                end=group[-1][2],
                times=[t for _, t, _ in group],
                marks=marks,
                rows=rows,
                size=size,
            )
        )
    return dict(
        width=w,
        height=HEIGHT,
        cues=cues,
        highlight=highlight,
        family=family,
        motion=motion,
        color=d.color or LEGACY.get(style, "white"),
        accent=d.accent or STYLES.get(style, "#ffdb3d"),
        box=d.box,
        opacity=(78 if clean else 0) if d.opacity < 0 else d.opacity,
        stroke=(0 if clean else 6) if d.stroke < 0 else d.stroke,
        offset=d.offset / 1000,
    )


def paint(p, cue, index, pop, alpha):
    w = p["width"]
    im = Image.new("RGBA", (w, HEIGHT))
    if cue:
        draw = ImageDraw.Draw(im)
        face = font(INTER if p["family"] == "Inter" else ANTON, cue["size"])
        for row in cue["rows"]:
            x, y = row["x"], row["y"]
            if p["opacity"]:
                draw.rounded_rectangle(
                    (
                        x - 12,
                        y - face.size * 0.7,
                        x + row["width"] + 12,
                        y + face.size * 0.7,
                    ),
                    radius=10,
                    fill=(*ImageColor.getrgb(p["box"]), round(2.55 * p["opacity"])),
                )
            for word in row["words"]:
                i = word["i"]
                lit = (
                    i == index
                    if p["highlight"] == "Active"
                    else p["highlight"] == "Keyword" and i in cue["marks"]
                )
                draw.text(
                    (x + word["x"], y),
                    word["text"],
                    font=face,
                    anchor="lm",
                    fill=p["accent"] if lit else p["color"],
                    stroke_width=round(face.size * p["stroke"] / 100),
                    stroke_fill="black",
                )
        if pop:
            scale = 1 - pop
            im = im.transform(
                im.size,
                Image.Transform.AFFINE,
                (scale, 0, w * pop / 2, 0, scale, HEIGHT * pop / 2),
                Image.Resampling.BILINEAR,
            )
        if alpha < 1:
            im.putalpha(im.getchannel("A").point(lambda v: round(v * alpha)))
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def frames(edit, w, h, style, rate):
    p = plan(edit, w, h, style)
    cues = iter(p["cues"])
    cue = next(cues, None)
    previous = None
    for frame in range(math.ceil((edit.end - edit.start) * rate) + 2):
        t = edit.start + frame / rate - p["offset"]
        while cue and cue["end"] <= t:
            cue = next(cues, None)
        current = cue if cue and cue["start"] <= t else None
        index, pop, alpha = -1, 0, 1
        if current:
            age = t - current["start"]
            if p["highlight"] == "Active":
                index = sum(s <= t for s in current["times"]) - 1
                age = t - current["times"][index]
            if p["motion"] == "Pop":
                pop = round(0.045 * max(0, 1 - age / 0.15), 2)
            if p["motion"] == "Fade":
                alpha = round(
                    min(1, 0.3 + min(t - current["start"], current["end"] - t) * 7), 1
                )
        key = (current, index, pop, alpha)
        if key != previous:
            png = paint(p, *key)
            previous = key
        yield png


class Opening(BaseModel):
    text: str = Field("", max_length=100)
    seconds: float = Field(3, ge=1, le=6)
    theme: Literal["Paper", "Yellow", "Dark"] = "Paper"


def title_png(opening, width, height):
    size, rows = layout(
        opening.text.split(),
        INTER,
        3,
        min(round(width * 0.066), round(height * 0.067)),
        width,
        "Center",
    )
    background = {"Paper": "#ffffff", "Yellow": "#ffda44", "Dark": "#111116"}[
        opening.theme
    ]
    return paint(
        dict(
            width=width,
            family="Inter",
            box=background,
            opacity=100,
            color="white" if opening.theme == "Dark" else "#111116",
            highlight="None",
            stroke=0,
        ),
        dict(size=size, rows=rows),
        -1,
        0,
        1,
    )
