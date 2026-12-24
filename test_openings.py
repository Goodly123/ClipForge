import unittest, subprocess, tempfile
from pathlib import Path
from unittest.mock import patch
import numpy as np
import engine, finishing
from studio import Edit


class OpeningTests(unittest.TestCase):
    def edit(self, excluded):
        return Edit(
            start=0,
            end=3,
            style="Off",
            focus=50,
            ratio="9:16",
            framing="Wide",
            enhance=False,
            lines=[],
            opening=dict(text="What did we learn?", theme="Yellow", seconds=1),
            exclude=[dict(start=a, end=b) for a, b in excluded],
        )

    def test_union(self):
        e = self.edit([(1, 2), (1.5, 2.5)])
        self.assertEqual(finishing.merge_cuts(e, [(0.5, 1.2)], 30), [(0.5, 2.5)])

    def test_trim_edges(self):
        graph = finishing.audio_graph(0, 3, [(0, 1), (2, 3)], False)
        self.assertIn("atrim=start=1:end=2", graph)
        self.assertNotIn("asplit", graph)

    def test_cut_and_title(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "source.mp4"
            out = Path(folder) / "export.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=red:s=320x180:r=25:d=3,drawbox=color=green:t=fill:enable='between(t,1,1.99)',drawbox=color=blue:t=fill:enable='gte(t,2)'",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=48000:cl=mono:d=3",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    src,
                ],
                check=True,
            )
            with patch("engine.hardware_available", return_value=False):
                report = engine.render(src, out, self.edit([(1, 2)]))
            self.assertAlmostEqual(report["duration"], 2, places=1)
            self.assertFalse(any("sync" in w for w in report["warnings"]))
            frames = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    out,
                    "-vf",
                    "fps=1,scale=108:192",
                    "-pix_fmt",
                    "rgb24",
                    "-f",
                    "rawvideo",
                    "-",
                ]
            )
            first, last = np.frombuffer(frames, dtype=np.uint8).reshape(2, 192, 108, 3)
            self.assertGreater(first[96, 54, 0], 200)
            self.assertGreater(last[96, 54, 2], 200)
            self.assertGreater(first[30:55, :, 0].max(), 190)
            self.assertLess(last[30:55].max(), 10)
