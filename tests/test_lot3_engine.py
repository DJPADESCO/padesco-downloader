import hashlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tests.test_app_lot1  # noqa: F401, E402
import app as padesco_app  # noqa: E402
import download_engine  # noqa: E402


class FakeHttpResponse:
    def __init__(self, data, status=200, headers=None):
        self._stream = io.BytesIO(data)
        self.status = status
        self.headers = headers or {}

    def read(self, size=-1):
        return self._stream.read(size)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class Lot3EngineTests(unittest.TestCase):
    def test_segmented_parallel_download_ordered_assembly_and_checksum(self):
        payload = b"".join(bytes([i % 256]) * 1024 for i in range(64))  # 64 Ko
        total = len(payload)
        sha256_hex = hashlib.sha256(payload).hexdigest()
        seen_ranges = []

        def fake_opener(req, timeout=15):
            if req.get_method() == "HEAD":
                return FakeHttpResponse(
                    b"",
                    status=200,
                    headers={
                        "Accept-Ranges": "bytes",
                        "Content-Length": str(total),
                        "ETag": '"v1"',
                        "X-Checksum-Sha256": sha256_hex,
                    },
                )
            rng = req.get_header("Range")
            seen_ranges.append(rng)
            assert rng and rng.startswith("bytes=")
            start_s, end_s = rng[6:].split("-")
            start = int(start_s)
            end = int(end_s)
            return FakeHttpResponse(
                payload[start:end + 1],
                status=206,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{total}",
                    "Content-Length": str(end - start + 1),
                },
            )

        with tempfile.TemporaryDirectory() as tmp:
            part = Path(tmp) / "large.bin.part"
            written = download_engine.download_file_robust(
                "https://example.com/large.bin",
                part,
                opener=fake_opener,
                num_segments=4,
                min_segmented_size=1024,
            )
            self.assertEqual(written, total)
            self.assertEqual(part.read_bytes(), payload)
            self.assertIn("bytes=0-0", seen_ranges)
            self.assertEqual(len(list(Path(tmp).glob("*.seg*"))), 0)

    def test_segmented_resume_after_interruption(self):
        payload = b"ABCD" * 4096  # 16 Ko
        total = len(payload)
        segments = download_engine.compute_segments(total, 4)
        requested_ranges = []

        def fake_opener(req, timeout=15):
            if req.get_method() == "HEAD":
                return FakeHttpResponse(
                    b"",
                    status=200,
                    headers={
                        "Accept-Ranges": "bytes",
                        "Content-Length": str(total),
                        "ETag": '"resume-1"',
                    },
                )
            rng = req.get_header("Range")
            requested_ranges.append(rng)
            start_s, end_s = rng[6:].split("-")
            start, end = int(start_s), int(end_s)
            return FakeHttpResponse(
                payload[start:end + 1],
                status=206,
                headers={"Content-Range": f"bytes {start}-{end}/{total}"},
            )

        with tempfile.TemporaryDirectory() as tmp:
            part = Path(tmp) / "video.mp4.part"
            meta_path = Path(str(part) + ".meta.json")
            meta_path.write_text(
                json.dumps({
                    "url": "https://example.com/video.mp4",
                    "total": total,
                    "etag": '"resume-1"',
                    "last_modified": None,
                    "segments": [list(s) for s in segments],
                }),
                encoding="utf-8",
            )
            # Segment 0 complet, segment 1 partiel (100 octets)
            s0, e0 = segments[0]
            s1, e1 = segments[1]
            Path(f"{part}.seg0").write_bytes(payload[s0:e0 + 1])
            Path(f"{part}.seg1").write_bytes(payload[s1:s1 + 100])

            written = download_engine.download_file_robust(
                "https://example.com/video.mp4",
                part,
                opener=fake_opener,
                num_segments=4,
                min_segmented_size=1024,
            )
            self.assertEqual(written, total)
            self.assertEqual(part.read_bytes(), payload)
            # Segment 0 ne doit pas être re-téléchargé (seulement la sonde 0-0), segment 1 reprend à s1+100
            self.assertIn(f"bytes={s1 + 100}-{e1}", requested_ranges)
            self.assertNotIn(f"bytes={s0}-{e0}", requested_ranges)

    def test_automatic_fallback_when_range_not_supported(self):
        payload = b"classic-stream-data" * 100

        def fake_opener(req, timeout=15):
            if req.get_method() == "HEAD":
                return FakeHttpResponse(
                    b"",
                    status=200,
                    headers={"Accept-Ranges": "none", "Content-Length": str(len(payload))},
                )
            return FakeHttpResponse(
                payload,
                status=200,
                headers={"Content-Length": str(len(payload))},
            )

        with tempfile.TemporaryDirectory() as tmp:
            part = Path(tmp) / "doc.pdf.part"
            written = download_engine.download_file_robust(
                "https://example.com/doc.pdf",
                part,
                opener=fake_opener,
                num_segments=4,
                min_segmented_size=100,
            )
            self.assertEqual(written, len(payload))
            self.assertEqual(part.read_bytes(), payload)

    def test_rejects_corrupted_checksum(self):
        payload = b"real-content" * 100

        def fake_opener(req, timeout=15):
            if req.get_method() == "HEAD":
                return FakeHttpResponse(
                    b"",
                    status=200,
                    headers={"Accept-Ranges": "none", "Content-Length": str(len(payload))},
                )
            return FakeHttpResponse(
                payload,
                status=200,
                headers={
                    "Content-Length": str(len(payload)),
                    "X-Checksum-Sha256": "0" * 64,
                },
            )

        with tempfile.TemporaryDirectory() as tmp:
            part = Path(tmp) / "bad.bin.part"
            with self.assertRaises(RuntimeError):
                download_engine.download_file_robust("https://example.com/bad.bin", part, opener=fake_opener)
            self.assertFalse(part.exists())

    def test_controlled_queue_executes_multiple_jobs_sequentially(self):
        order = []
        done_event = threading.Event()
        dq = download_engine.DownloadQueue()

        def task1(jid):
            order.append(("start", 1))
            time.sleep(0.03)
            dq.update(jid, status="done", percent=100, message="ok1")
            order.append(("end", 1))

        def task2(jid):
            order.append(("start", 2))
            dq.update(jid, status="done", percent=100, message="ok2")
            order.append(("end", 2))
            done_event.set()

        id1, pos1 = dq.enqueue("Item 1", task1)
        id2, pos2 = dq.enqueue("Item 2", task2)
        self.assertEqual(pos1, 0)
        self.assertGreaterEqual(pos2, 0)
        self.assertTrue(done_event.wait(timeout=2))
        self.assertEqual(order, [("start", 1), ("end", 1), ("start", 2), ("end", 2)])
        snap = dq.snapshot()
        self.assertEqual(len(snap["queue"]), 2)

    def test_no_reencoding_in_original_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(padesco_app.platform_support, "find_ffmpeg", return_value="/usr/bin/ffmpeg"):
                v_opts = padesco_app.build_options("video", 1080, "original", "192", base_dir=tmp)
                self.assertEqual(v_opts["postprocessors"], [])
                self.assertNotIn("merge_output_format", v_opts)

                a_opts = padesco_app.build_options("audio", None, "original", "320", base_dir=tmp)
                self.assertEqual(a_opts["postprocessors"], [])


if __name__ == "__main__":
    unittest.main()
