import io, unittest, subprocess, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from PIL import Image
import numpy as np
from framing import smooth, camera
from finishing import captions, pauses, artwork, emphasis
from editorial import rank
from speech import suggestions, cues
import meme, engine
from test_editorial import transcript


class EditingTests(unittest.TestCase):
    def test_genre_and_conclusion(self):
        cases = {
            "Story": (
                "How did losing my father change my life?",
                "My father died the same day and I was afraid to tell my family.",
                "I learned that asking my family for help changed my life.",
            ),
            "Debate": (
                "Why is your argument wrong?",
                "I disagree because the study excluded half the population.",
                "The evidence actually shows the opposite result.",
            ),
            "Comedy": (
                "Why did the audience laugh at my worst joke?",
                "I forgot my lines and my mother had to finish the punchline for me!",
                "That mistake got the biggest laugh of the night!",
            ),
            "Technology": (
                "How can you make a Python model run twice as fast?",
                "The software wastes time reading the same data.",
                "Save the data in memory instead and test the speed again.",
            ),
        }
        for genre, story in cases.items():
            with self.subTest(genre=genre):
                c = rank(transcript(*story), 18)[0]
                self.assertEqual(c.get("category"), genre)
                self.assertEqual(c["takeaway"], story[-1])

    def test_lexical_fallback(self):
        with patch("editorial.embeddings", return_value=None):
            result = rank(
                transcript(
                    "Why did customers leave?",
                    "The price doubled and we lost 500 customers because of it.",
                ),
                12,
            )
            self.assertEqual(result[0].get("analysis"), "Lexical fallback")

    def test_pauses_require_silence(self):
        edit = NS(tighten=True, voice="Original", start=5, end=20, lines=[])
        for quiet in (False, [6, 7]):
            self.assertFalse(
                pauses([dict(words=[dict(quiet=quiet)])], edit, "Finance", 25)
            )
        lines = [dict(words=[dict(quiet=[9, 12])])]
        self.assertEqual(pauses(lines, edit, "Finance", 25), [(4.28, 6.68)])
        for category in ["Comedy", "Story", "Motivation"]:
            self.assertFalse(pauses(lines, edit, category, 25))
        edit.voice = "Daniel"
        self.assertFalse(pauses(lines, edit, "Finance", 25))

    def test_speaker_hysteresis(self):
        def frame(i, x, mouth):
            return dict(
                t=i * 0.33,
                cut=False,
                boxes=[
                    [x, 0.4, 0.2, 0.2, 0, 0.3, 1],
                    [0.8, 0.4, 0.16, 0.2, mouth, 0.3, 1],
                ],
            )

        path, switches = smooth(
            [frame(i, 0.2 + 0.005 * (i % 2), 0.1 if i == 6 else 0) for i in range(7)]
        )
        self.assertEqual(len(path), 1)
        self.assertEqual(switches, 0)
        _, switches = smooth([frame(i, 0.2, 0.1 * (i % 2)) for i in range(3)])
        self.assertEqual(switches, 1)

    def test_panel_layout(self):
        e = NS(start=0, end=4, zone=68, focus=50, framing="Auto", style="Auto")
        for n, layout in [(0, "Wide"), (1, "Follow"), (2, "Duo"), (3, "Wide")]:
            boxes = [[0.2 + 0.3 * i, 0.4, 0.15, 0.2, 0.01, 0.3, 0.96] for i in range(n)]
            data = dict(
                aspect=16 / 9, vision=True, frames=[dict(t=0, cut=False, boxes=boxes)]
            )
            _, _, result = camera(data, e, 1080, 1920, "Debate")
            self.assertEqual(result["layout"], layout)

    def test_rapid_words_preserved(self):
        words = [
            dict(start=i / 9, end=(i + 1) / 9, text="word" + str(i)) for i in range(50)
        ]
        groups = cues(words)
        self.assertTrue(all(len(c["words"]) <= 6 for c in groups))
        self.assertEqual([w for c in groups for w in c["words"]], words)

    def test_proper_noun_suggestion_is_not_replacement(self):
        words = [dict(text="ClipForge", confidence=0.99)] * 2 + [
            dict(text="ClipFoge", confidence=0.4)
        ]
        suggestions([dict(words=words)])
        self.assertEqual(words[-1]["text"], "ClipFoge")
        self.assertEqual(words[-1]["suggestion"], "ClipForge")

    def test_safe_captions(self):
        for style in ("Viral", "Premium", "Educational", "Cinematic", "Dynamic"):
            image = Image.open(
                io.BytesIO(artwork(1080, 1920, style, "We saved 80% of the cost", 2))
            )
            l, t, r, b = image.getbbox()
            self.assertTrue(l >= 55 and r <= 985 and t > 0 and b < 216)
        self.assertEqual(emphasis(["we", "went", "out"], set()), -1)
        self.assertEqual(emphasis(["we", "saved", "80%"], set()), 2)

    def test_meme(self):
        text = "an ordinary afternoon\nuntil this happened 💀"
        edit = NS(meme=text, start=0, end=2, lines=[])
        frames = list(captions(edit, 1080, 1920, "Meme", set()))
        self.assertEqual(frames[0], frames[-1])
        image = np.array(Image.open(io.BytesIO(frames[0])))
        self.assertEqual(len(meme.layout(text, 1080)[0]), 2)
        self.assertTrue((image[:, :, 3] > 0).any())
        self.assertFalse(image[:, :45, 3].any())

    def test_encoded_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "fixture.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=orange:s=480x270:r=25:d=3",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=300:duration=3",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    path,
                ],
                check=True,
            )
            edit = NS(
                start=0,
                end=3,
                framing="Auto",
                style="Meme",
                meme="a steady frame",
                lines=[],
                focus=50,
                zone=68,
                ratio="9:16",
                enhance=True,
                voice="Original",
                tighten=True,
            )
            out = folder / "proof.mp4"
            with patch("engine.hardware_available", return_value=False):
                report = engine.render(
                    path,
                    out,
                    edit,
                    source_lines=[dict(words=[dict(quiet=[0.4, 2.55])])],
                )
            self.assertEqual(report["resolution"], "1080 × 1920")
            self.assertAlmostEqual(
                report["duration"], 3 - report["removed"], delta=0.05
            )
            self.assertTrue(report["removed"] > 1.4)
            frame = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    out,
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb24",
                    "-f",
                    "rawvideo",
                    "-",
                ]
            )
            px = np.frombuffer(frame, dtype="uint8").reshape(1920, 1080, 3)
            self.assertLess(px[200].max(), 10)
            self.assertGreater(px[500, :, 0].mean(), 220)
            self.assertLess(px[1700].max(), 10)
            self.assertTrue((px[1030:1210, :, 2] > 200).any())
