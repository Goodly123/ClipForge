import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from media import MediaError, youtube_url, download_youtube, phrases


class MediaTests(unittest.TestCase):
    def test_normalize_links(self):
        expected = "https://www.youtube.com/watch?v=AbCdEfGhI_1"
        for url in [
            expected + "&list=ignored",
            "youtu.be/AbCdEfGhI_1?t=10",
            "https://youtube.com/shorts/AbCdEfGhI_1",
        ]:
            self.assertEqual(youtube_url(url), expected)

    def test_invalid_urls(self):
        for url in [
            "file:///test",
            "https://youtube.com.example.org/watch?v=AbCdEfGhI_1",
            "https://example.org",
            "https://youtube.com/playlist?list=test",
            "https://youtu.be/short",
        ]:
            with self.assertRaises(MediaError):
                youtube_url(url)

    def test_import_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def fake_run(args, **kwargs):
                self.assertEqual(
                    args[-1], "https://www.youtube.com/watch?v=AbCdEfGhI_1"
                )
                (folder / "source.mp4").write_bytes(b"test")
                return SimpleNamespace(returncode=0, stdout="Test Title", stderr="")

            with patch("media.subprocess.run", side_effect=fake_run):
                self.assertEqual(
                    download_youtube(folder, "https://youtu.be/AbCdEfGhI_1"),
                    "Test Title",
                )
                self.assertEqual((folder / "original").read_bytes(), b"test")

    def test_phrases(self):
        lines = [
            SimpleNamespace(start=i, end=i + 1, text=t)
            for i, t in enumerate(["Skip", "Read", "me.", "", "Finish"])
        ]
        self.assertEqual(
            phrases(SimpleNamespace(start=1, end=4.8, lines=lines)),
            [[1, 3, "Read me."], [4, 4.8, "Finish"]],
        )
