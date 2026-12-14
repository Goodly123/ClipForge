"""Two-line, outlined, sentence-case meme layout for a centered square picture."""

import re, io
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from finishing import INTER, STRIP

# Keep skin tones, variation selectors and joined emoji together.
EMOJI = re.compile(
    r"([\U0001f000-\U0001faff\u2600-\u27bf](?:\ufe0f|[\U0001f3fb-\U0001f3ff]|\u200d[\U0001f000-\U0001faff\u2600-\u27bf])*)"
)


@lru_cache(maxsize=80)
def bold(size):
    font = ImageFont.truetype(INTER, size)
    try:
        font.set_variation_by_axes([740])
    except (OSError, ValueError, AttributeError):
        pass
    return font


def runs(text, font):
    for i, run in enumerate(EMOJI.split(text)):
        if run:
            yield run, bool(i % 2), font.size if i % 2 else font.getlength(run)


def measure(text, font):
    return sum(w for _, _, w in runs(text, font))


def layout(text, width):
    # Prefer a typed line break, otherwise balance a second line without orphaning a word.
    words = text.split()
    if not words:
        return [], bold(60)
    parts = [" ".join(l.split()) for l in text.splitlines() if l.strip()]
    limit = width * 0.81
    for size in range(61, 13, -1):
        font = bold(size)
        if len(parts) == 2:
            lines = parts
        elif measure(" ".join(words), font) <= limit:
            lines = [" ".join(words)]
        elif len(words) == 1:
            continue
        else:
            widths = [measure(w, font) for w in words]
            space = font.getlength(" ")
            total = sum(widths) + (len(words) - 2) * space
            choices = []
            left = 0
            for n, w in enumerate(widths[:-1], 1):
                left += w + (space if n > 1 else 0)
                if max(left, total - left) <= limit:
                    choices.append((abs(left - total * 0.57), n))
            if not choices:
                continue
            split = min(choices)[1]
            lines = [" ".join(words[:split]), " ".join(words[split:])]
        if all(measure(l, font) <= limit for l in lines):
            return lines, font
    return [" ".join(words)], bold(15)


@lru_cache(maxsize=120)
def glyph(symbol):
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Apple Color Emoji.ttc", 96)
        tile = Image.new("RGBA", (110, 110))
        ImageDraw.Draw(tile).text((4, 4), symbol, font=font, embedded_color=True)
        return tile
    except OSError:
        return None


def image(text, width=1080):
    lines, font = layout(text, width)
    im = Image.new("RGBA", (width, STRIP))
    draw = ImageDraw.Draw(im)
    for n, line in enumerate(lines):
        line_width = measure(line, font)
        x = width * 0.468 - line_width / 2
        y = STRIP / 2 + (n - (len(lines) - 1) / 2) * font.size * 1.35
        for run, emoji, advance in runs(line, font):
            if emoji and (tile := glyph(run)):
                size = round(font.size * 1.17)
                im.alpha_composite(
                    tile.resize((size, size), Image.Resampling.LANCZOS),
                    (round(x), round(y - size / 2)),
                )
            else:
                draw.text(
                    (x, y),
                    run,
                    font=font,
                    anchor="lm",
                    fill="white",
                    stroke_width=max(2, round(font.size * 0.086)),
                    stroke_fill="black",
                )
            x += advance
    if lines and max(measure(l, font) for l in lines) > width * 0.81:
        # Accommodate an unusually long unbroken URL without cropping either end.
        full = Image.new("RGBA", (int(measure(lines[0], font)) + 32, STRIP))
        ImageDraw.Draw(full).text(
            (12, STRIP // 2),
            lines[0],
            font=font,
            anchor="lm",
            fill="white",
            stroke_width=2,
            stroke_fill="black",
        )
        im = Image.new("RGBA", (width, STRIP))
        im.paste(full.resize((int(width * 0.81), STRIP)), (int(width * 0.063), 0))
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()
