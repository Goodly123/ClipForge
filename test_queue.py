import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch
from fastapi import HTTPException
import studio


class QueueTests(unittest.TestCase):
    def test_fifo_cancel_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(
            max_workers=1
        ) as pool, patch.multiple(
            studio, root=Path(tmp), jobs={}, pending={}, queue_entries={}, pool=pool
        ):
            started = Event()
            resume = Event()
            ran = []

            def process(folder):
                studio.jobs[folder.name] = {"status": "Reading video"}
                started.set()
                resume.wait(4)
                ran.append(folder.name)
                studio.jobs[folder.name] = {"done": True}

            ids = [uuid.uuid4() for _ in range(3)]
            for id in ids:
                folder = Path(tmp) / id.hex
                folder.mkdir()
                studio.enqueue(id.hex, "clip", "Import", folder, process)
            self.assertTrue(started.wait(2))
            try:
                self.assertEqual(
                    [j.get("position") for j in studio.queue()], [None, 1, 2]
                )
                with self.assertRaises(HTTPException):
                    studio.remove_job(ids[0])
                studio.remove_job(ids[1])
                self.assertFalse((Path(tmp) / ids[1].hex).exists())
                self.assertEqual(studio.queue()[-1]["position"], 1)
            finally:
                resume.set()
            pool.shutdown()
            self.assertEqual(ran, [ids[0].hex, ids[2].hex])
            studio.remove_job(ids[0])
            self.assertTrue((Path(tmp) / ids[0].hex).exists())
            self.assertEqual(len(studio.queue()), 1)
            self.assertTrue(studio.queue()[0]["done"])
            self.assertFalse(studio.pending)
