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

    def test_export_lane_and_safe_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(
            max_workers=1
        ) as renders, patch.multiple(
            studio,
            root=Path(tmp),
            jobs={},
            pending={},
            queue_entries={},
            export_pool=renders,
        ):
            project = uuid.uuid4()
            folder = Path(tmp) / project.hex
            folder.mkdir()
            studio.save(folder, dict(name="source", duration=5, exports=[]))
            first = Event()
            resume = Event()

            def render(folder, key, edit):
                studio.jobs[key] = {"status": "Rendering"}
                first.set()
                resume.wait(4)
                studio.jobs[key] = {"done": True}

            with patch.object(studio, "export", render):
                edit = studio.Edit(
                    start=0, end=3, focus=50, ratio="9:16", style="Off", lines=[]
                )
                studio.create_export(project, edit)
                self.assertTrue(first.wait(2))
                try:
                    second = studio.create_export(project, edit)
                    third = studio.create_export(project, edit)
                    self.assertEqual(studio.queue()[-1]["position"], 2)
                    studio.remove_job(uuid.UUID(second["id"]))
                    self.assertTrue((folder / "project.json").exists())
                    self.assertEqual(studio.queue()[-1]["position"], 1)
                    with self.assertRaises(HTTPException):
                        studio.delete(project)
                finally:
                    resume.set()
                renders.shutdown()
                self.assertTrue(studio.jobs[third["id"]]["done"])
                self.assertTrue(folder.exists())
