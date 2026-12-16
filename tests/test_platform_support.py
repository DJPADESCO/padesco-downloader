import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import platform_support


class PlatformSupportTests(unittest.TestCase):
    def test_detects_windows_without_android(self):
        with mock.patch.object(platform_support.sys, "platform", "win32"), \
             mock.patch.object(platform_support.os, "name", "nt"), \
             mock.patch.object(platform_support.platform, "system", return_value="Windows"), \
             mock.patch.dict(os.environ, {"TERMUX_VERSION": "0.118.0"}, clear=False):
            self.assertTrue(platform_support.is_windows())
            self.assertFalse(platform_support.is_android())
            self.assertEqual(platform_support.get_platform(), "windows")

    def test_detects_android_termux(self):
        with mock.patch.object(platform_support.sys, "platform", "linux"), \
             mock.patch.object(platform_support.os, "name", "posix"), \
             mock.patch.object(platform_support.platform, "system", return_value="Linux"), \
             mock.patch.dict(os.environ, {"TERMUX_VERSION": "0.118.0"}, clear=False):
            self.assertFalse(platform_support.is_windows())
            self.assertTrue(platform_support.is_android())
            self.assertEqual(platform_support.get_platform(), "android")

    def test_default_download_dir_windows_and_android(self):
        fake_home = Path("/tmp/fake_user")
        with mock.patch.object(platform_support.Path, "home", return_value=fake_home):
            with mock.patch.object(platform_support, "is_android", return_value=False), \
                 mock.patch.object(platform_support, "is_windows", return_value=True), \
                 mock.patch.object(platform_support, "_windows_downloads_dir", return_value=fake_home / "Downloads"):
                self.assertEqual(
                    platform_support.get_default_download_dir(),
                    fake_home / "Downloads" / "PADESCO Downloader",
                )

            with mock.patch.object(platform_support, "is_android", return_value=True), \
                 mock.patch.object(platform_support, "is_windows", return_value=False):
                self.assertEqual(
                    platform_support.get_default_download_dir(),
                    fake_home / "storage" / "downloads" / "PADESCO Downloader",
                )

    def test_configured_download_dir_env_override(self):
        with mock.patch.dict(os.environ, {"PADESCO_DOWNLOAD_DIR": "/tmp/custom_pdl"}, clear=False):
            self.assertEqual(platform_support.get_download_dir(), Path("/tmp/custom_pdl"))

    def test_windows_never_calls_termux_or_am_commands(self):
        with mock.patch.object(platform_support, "is_android", return_value=False), \
             mock.patch.object(platform_support.subprocess, "run") as run_mock, \
             mock.patch.object(platform_support.webbrowser, "open") as web_mock:
            self.assertFalse(platform_support.acquire_wake_lock())
            self.assertFalse(platform_support.release_wake_lock())
            self.assertFalse(platform_support.scan_media("/tmp/video.mp4"))
            platform_support.open_browser("http://127.0.0.1:8765")

            run_mock.assert_not_called()
            web_mock.assert_called_once_with("http://127.0.0.1:8765")

    def test_android_calls_termux_and_am_commands(self):
        with mock.patch.object(platform_support, "is_android", return_value=True), \
             mock.patch.object(platform_support.subprocess, "run") as run_mock:
            self.assertTrue(platform_support.acquire_wake_lock())
            self.assertTrue(platform_support.release_wake_lock())
            self.assertTrue(platform_support.scan_media("/tmp/video.mp4"))
            platform_support.open_browser("http://127.0.0.1:8765")

            called_cmds = [call.args[0][0] for call in run_mock.call_args_list]
            self.assertEqual(
                called_cmds,
                ["termux-wake-lock", "termux-wake-unlock", "am", "termux-open-url"],
            )

    def test_format_saved_path_handles_outside_base_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "Downloads" / "PADESCO Downloader"
            inside = base / "Videos" / "clip.mp4"
            outside = Path("/other_drive/USB/clip.mp4")

            self.assertEqual(
                platform_support.format_saved_path(inside, base),
                str(Path("PADESCO Downloader") / "Videos" / "clip.mp4"),
            )
            self.assertEqual(platform_support.format_saved_path(outside, base), str(outside))

    def test_is_local_host(self):
        for host in ("127.0.0.1:8765", "localhost:8765", "[::1]:8765", "localhost", "127.0.0.1"):
            self.assertTrue(platform_support.is_local_host(host, 8765), host)
        for host in ("0.0.0.0:8765", "192.168.1.5:8765", "example.com:8765", "localhost:9999", ""):
            self.assertFalse(platform_support.is_local_host(host, 8765), host)

    def test_parse_content_range(self):
        self.assertEqual(platform_support.parse_content_range("bytes 100-199/500"), (100, 199, 500))
        self.assertEqual(platform_support.parse_content_range("bytes 0-99/*"), (0, 99, None))
        self.assertIsNone(platform_support.parse_content_range("bytes 200-100/500"))
        self.assertIsNone(platform_support.parse_content_range("bytes 0-500/500"))
        self.assertIsNone(platform_support.parse_content_range("invalid"))
        self.assertIsNone(platform_support.parse_content_range(None))

    def test_sanitize_filename_stem_windows_safe(self):
        self.assertEqual(platform_support.sanitize_filename_stem('a<b>c:d/e\\f|g?h*i'), "a_b_c_d_e_f_g_h_i")
        self.assertEqual(platform_support.sanitize_filename_stem("CON"), "_CON")
        self.assertEqual(platform_support.sanitize_filename_stem("..."), "fichier")

    def test_ffmpeg_missing_message_by_platform(self):
        with mock.patch.object(platform_support, "is_windows", return_value=True), \
             mock.patch.object(platform_support, "is_android", return_value=False):
            self.assertIn("winget install Gyan.FFmpeg", platform_support.ffmpeg_missing_message())

        with mock.patch.object(platform_support, "is_windows", return_value=False), \
             mock.patch.object(platform_support, "is_android", return_value=True):
            self.assertIn("pkg install -y ffmpeg", platform_support.ffmpeg_missing_message())


if __name__ == "__main__":
    unittest.main()
