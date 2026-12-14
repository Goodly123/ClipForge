import unittest
from editorial import rank, WEIGHTS, band
from speech import cues


def transcript(*texts):
    return [
        dict(text=t, start=i * 6 + 0.2, end=i * 6 + 5.8) for i, t in enumerate(texts)
    ]


class EditorialTests(unittest.TestCase):
    def test_explained_fact(self):
        story = transcript(
            "Welcome back to the show.",
            "Why did sales fall by half?",
            "We raised the price from ten to fifty dollars.",
            "But our team fixed the pricing error and sales rose by 80 percent.",
        )
        clip = rank(story, 18)[0]
        self.assertGreaterEqual(clip["start"], 6)
        self.assertEqual(clip["hook"], story[1]["text"])
        self.assertEqual(clip["takeaway"], story[-1]["text"])
        self.assertEqual(
            clip["score"],
            round(sum(clip["scores"][k] * v for k, v in WEIGHTS.items()) / 100),
        )
        self.assertEqual(clip["band"], band(clip["score"]))
        self.assertEqual(clip["category"], "Finance")

    def test_end_and_quality(self):
        story = transcript(
            "How do you save money?", "We saved 80 dollars because the price dropped."
        )
        self.assertTrue(rank(story, 12, visual=lambda a, b: 0)[0]["manual"])
        story[-1]["text"] = "We saved money because"
        self.assertTrue(rank(story, 12)[0]["manual"])

    def test_boundaries(self):
        self.assertEqual(
            [band(s) for s in (59, 60, 70, 80, 90)],
            ["Reject", "Backup", "Needs refinement", "Strong", "Exceptional"],
        )
        words = [
            dict(start=i * 0.2, end=(i + 1) * 0.2, text=w)
            for i, w in enumerate("This worked. How did you do it?".split())
        ]
        lines = cues(words)
        self.assertEqual(lines[0]["text"], "This worked.")
        self.assertEqual(sum((l["words"] for l in lines), []), words)
