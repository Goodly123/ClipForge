import io, unittest
from PIL import Image
from pydantic import ValidationError
from studio import Edit, Word
import typography as art
import descriptions


def edit(*texts, **design):
    return Edit(
        start=0,
        end=10,
        ratio="9:16",
        style="Viral",
        focus=50,
        lines=[
            dict(start=i * 2, end=i * 2 + 2, text=text) for i, text in enumerate(texts)
        ],
        design=design,
    )


class TypographyTests(unittest.TestCase):
    def test_reflow_keeps_source_and_speaker_boundaries(self):
        e = edit(
            "Here are five reasons why",
            "we chose to start today.",
            "A new speaker",
            "continues",
        )
        e.lines[-1].speaker = 2
        old = e.model_dump()
        self.assertEqual([len(g) for g in art.groups(e)], [10, 3, 1])
        self.assertEqual(e.model_dump(), old)

    def test_timing(self):
        e = edit("a b c d", count=2)
        e.lines[0].words = [
            Word(text=t, start=i * 0.45, end=i * 0.45 + 0.42)
            for i, t in enumerate("abcd")
        ]
        self.assertEqual(list(art.groups(e))[1][0][1], 0.9)
        e.start = 0.5
        self.assertEqual(list(art.groups(e))[0][0], ("b", 0.5, 0.87))
        e.lines[0].text = "new words"
        self.assertEqual(list(art.groups(e))[0][1], ("words", 1, 2))

    def test_long_and_wide(self):
        e = edit(
            "These captions have enough words to wrap onto multiple lines and still fit inside the frame when you export.",
            rows=4,
            count=20,
            size=160,
        )
        for w, h in [(1080, 1920), (1080, 1080), (1920, 1080)]:
            p = art.plan(e, w, h, "Viral")
            rows = p["cues"][0]["rows"]
            self.assertTrue(1 < len(rows) <= 4)
            self.assertTrue(all(0 < r["x"] < r["x"] + r["width"] < w for r in rows))
            im = Image.open(io.BytesIO(next(art.frames(e, w, h, "Viral", 24))))
            x, y, r, b = im.getbbox()
            self.assertTrue(0 < x < r < w and 0 < y < b < art.HEIGHT)

    def test_delayed_keyword(self):
        e = edit(
            "one two",
            highlight="Keyword",
            keywords="two",
            accent="#00ff00",
            motion="Still",
            offset=500,
        )
        frames = art.frames(e, 1080, 1920, "Viral", 2)
        self.assertFalse(Image.open(io.BytesIO(next(frames))).getbbox())
        pixels = Image.open(io.BytesIO(next(frames))).getcolors(1000000)
        self.assertIn((0, 255, 0, 255), dict((color, n) for n, color in pixels))

    def test_bounds(self):
        for bad in (dict(rows=0), dict(count=21), dict(accent="red"), dict(size=500)):
            with self.assertRaises(ValidationError):
                edit("test", **bad)

    def test_post_controls(self):
        text = "What changed? " + "We tested the monthly plan with customers. " * 40
        short = descriptions.fallback(
            descriptions.Source(transcript=text, length="Short")
        )
        long = descriptions.fallback(
            descriptions.Source(
                transcript=text,
                length="Long",
                tone="Punchy",
                hashtags=False,
                cta="Join us.",
            )
        )
        self.assertEqual(len({long.tiktok, long.instagram, long.youtube}), 3)
        for k in ("tiktok", "instagram", "youtube"):
            post = getattr(long, k)
            self.assertGreater(len(post), len(getattr(short, k)))
            self.assertNotIn("#", post)
            self.assertTrue(post.endswith("Join us."))
