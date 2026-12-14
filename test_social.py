import os, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import descriptions, engine


class SocialTests(unittest.TestCase):
    def test_quantities(self):
        text = "The price was $50. Our company lost half its customers."
        self.assertFalse(
            descriptions.supported("Customers lost half their business.", text)
        )
        self.assertFalse(
            descriptions.supported("Our company lost 50% of customers.", text)
        )
        self.assertTrue(
            descriptions.supported("The company lost half its customers.", text)
        )

    def test_empty_input(self):
        with self.assertRaises(ValueError):
            descriptions.generate(descriptions.Source())

    @patch.dict(os.environ, {"CLIPFORGE_DESCRIPTIONS": "offline"})
    def test_offline(self):
        draft = descriptions.generate(
            descriptions.Source(
                transcript="Why did customers leave? We changed the price."
            )
        )
        self.assertEqual(draft["method"], "Clip excerpts")
        self.assertIn("#Business", draft["tiktok"])
        self.assertIn("We changed the price.", draft["instagram"])
        self.assertIn("#Shorts", draft["youtube"])
        self.assertEqual(draft["title"], "Why did customers leave?")
        self.assertEqual(len({draft[k] for k in ("tiktok", "instagram", "youtube")}), 3)

    @patch("descriptions.local_model", side_effect=OSError)
    def test_silent_clip(self, _):
        draft = descriptions.generate(
            descriptions.Source(context="A sunset above the mountains.")
        )
        self.assertIn("sunset", draft["instagram"])

    def test_full_picture_with_black_bars(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "edges.mp4"
            out = Path(tmp) / "proof.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=white:s=640x360:r=25:d=0.6,drawbox=x=0:y=0:w=32:h=360:color=red:t=fill,drawbox=x=608:y=0:w=32:h=360:color=blue:t=fill",
                    "-c:v",
                    "libx264",
                    p,
                ],
                check=True,
            )
            edit = SimpleNamespace(
                start=0,
                end=0.6,
                style="Meme",
                meme="test",
                framing="Wide",
                ratio="9:16",
                focus=0,
                zone=74,
                lines=[],
                enhance=False,
                tighten=False,
                voice="Original",
            )
            with patch("engine.hardware_available", return_value=False):
                report = engine.render(p, out, edit)
            self.assertEqual(report["layout"], "Wide")
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    out,
                    "-frames:v",
                    "1",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-",
                ]
            )
            px = np.frombuffer(raw, dtype="uint8").reshape(1920, 1080, 3)
            self.assertLess(px[:648].max(), 8)
            self.assertLess(px[1580:].max(), 8)
            self.assertGreater(px[960, 16, 0], 230)
            self.assertGreater(px[960, 1060, 2], 230)
            self.assertGreater(px[960, 540].min(), 240)
            rows = np.where(px[:, 540, 0] > 230)[0]
            self.assertAlmostEqual(rows[0], 656, delta=3)
            self.assertIn(1260, rows)
            self.assertNotIn(1270, rows)
