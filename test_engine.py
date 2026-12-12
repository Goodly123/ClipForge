import unittest
from engine import moments, caption_image
from PIL import Image
from io import BytesIO


class StudioTests(unittest.TestCase):
    def test_silent_source(self):
        self.assertEqual(
            moments([], 21, 15), [dict(start=0, end=15), dict(start=15, end=21)]
        )

    def test_short_source(self):
        self.assertEqual(moments([], 4.25, 60), [dict(start=0, end=4.25)])

    def test_long_interview(self):
        cues = [
            dict(start=i, end=i + 1.9, text="How do you start?")
            for i in range(0, 3600, 2)
        ]
        clips = moments(cues, 3600, 30)
        self.assertEqual(len(clips), 8)
        for clip in clips:
            self.assertTrue(20 < clip["end"] - clip["start"] < 40)
        clips.sort(key=lambda c: c["start"])
        for a, b in zip(clips, clips[1:]):
            self.assertLessEqual(a["end"] - b["start"], 1)

    def test_caption_alpha(self):
        for text in ("", "A short caption", "a" * 80):
            img = Image.open(BytesIO(caption_image(text, 1080, 1920, "Gold")))
            self.assertEqual(img.size, (1080, 192))
            self.assertEqual(bool(img.getbbox()), bool(text))


if __name__ == "__main__":
    unittest.main()
