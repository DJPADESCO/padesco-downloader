import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _install_test_stubs_if_needed():
    if "yt_dlp" not in sys.modules:
        yt_dlp_stub = types.ModuleType("yt_dlp")
        yt_dlp_utils = types.ModuleType("yt_dlp.utils")
        yt_dlp_utils.DownloadError = type("DownloadError", (Exception,), {})
        yt_dlp_stub.utils = yt_dlp_utils
        yt_dlp_stub.YoutubeDL = mock.MagicMock()
        sys.modules["yt_dlp"] = yt_dlp_stub
        sys.modules["yt_dlp.utils"] = yt_dlp_utils

    if "flask" not in sys.modules:
        flask_stub = types.ModuleType("flask")

        class DummyFlask:
            def __init__(self, name):
                self.name = name
                self.logger = mock.MagicMock()

            def route(self, *args, **kwargs):
                return lambda fn: fn

            def before_request(self, fn):
                return fn

            def run(self, *args, **kwargs):
                pass

        flask_stub.Flask = DummyFlask
        flask_stub.jsonify = lambda **kw: kw
        flask_stub.render_template = lambda name: name
        flask_stub.request = mock.MagicMock()
        sys.modules["flask"] = flask_stub


_install_test_stubs_if_needed()

import app as padesco_app  # noqa: E402
import platform_support  # noqa: E402


class FakeResponse:
    def __init__(self, payload, status=200, headers=None):
        self._stream = io.BytesIO(payload)
        self.status = status
        self.headers = headers or {}

    def read(self, size=-1):
        return self._stream.read(size)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class AppLot1Tests(unittest.TestCase):
    def test_requires_ffmpeg_matrix(self):
        self.assertFalse(padesco_app.requires_ffmpeg("audio", "original"))
        self.assertTrue(padesco_app.requires_ffmpeg("audio", "mp3"))
        self.assertFalse(padesco_app.requires_ffmpeg("video", "original"))
        self.assertTrue(padesco_app.requires_ffmpeg("video", "mp4"))
        self.assertTrue(padesco_app.requires_ffmpeg("video", "mkv"))
        self.assertTrue(padesco_app.requires_ffmpeg("video", "avi"))
        self.assertFalse(padesco_app.requires_ffmpeg("image", "original"))
        self.assertTrue(padesco_app.requires_ffmpeg("image", "jpg"))

    def test_build_options_with_and_without_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(platform_support, "find_ffmpeg", return_value=r"C:\ffmpeg\bin\ffmpeg.exe"):
                opts = padesco_app.build_options("audio", None, "mp3", "192", base_dir=tmp)
                self.assertIn("ffmpeg_location", opts)
                keys = [pp["key"] for pp in opts["postprocessors"]]
                self.assertEqual(keys, ["FFmpegExtractAudio", "FFmpegMetadata"])

            with mock.patch.object(platform_support, "find_ffmpeg", return_value=None):
                opts = padesco_app.build_options("audio", None, "original", "192", base_dir=tmp)
                self.assertNotIn("ffmpeg_location", opts)
                self.assertEqual(opts["postprocessors"], [])

    def test_run_direct_rejects_mismatched_content_range_on_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            part = folder / "sample.bin.part"
            part.write_bytes(b"01234")
            padesco_app.job_lock.acquire()
            fake_resp = FakeResponse(
                b"56789",
                status=206,
                headers={"Content-Range": "bytes 0-4/10", "Content-Length": "5"},
            )
            with mock.patch.object(platform_support, "is_android", return_value=False), \
                 mock.patch.object(padesco_app, "urlopen", return_value=fake_resp):
                padesco_app.run_direct("https://example.com/sample.bin", folder, "sample", ".bin", "original")

            self.assertEqual(padesco_app.job["status"], "error")
            self.assertFalse((folder / "sample.bin").exists())
            self.assertEqual(part.read_bytes(), b"01234")

    def test_run_direct_resumes_valid_206_and_completes_without_android_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            part = folder / "sample.bin.part"
            part.write_bytes(b"01234")
            padesco_app.job_lock.acquire()
            fake_resp = FakeResponse(
                b"56789",
                status=206,
                headers={"Content-Range": "bytes 5-9/10", "Content-Length": "5"},
            )
            with mock.patch.object(platform_support, "is_android", return_value=False), \
                 mock.patch.object(platform_support.subprocess, "run") as run_mock, \
                 mock.patch.object(padesco_app, "urlopen", return_value=fake_resp):
                padesco_app.run_direct("https://example.com/sample.bin", folder, "sample", ".bin", "original")

            run_mock.assert_not_called()
            self.assertEqual(padesco_app.job["status"], "done")
            self.assertEqual((folder / "sample.bin").read_bytes(), b"0123456789")


if __name__ == "__main__":
    unittest.main()
