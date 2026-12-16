import errno
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tests.test_app_lot1  # noqa: F401, E402
import app as padesco_app  # noqa: E402
import platform_support  # noqa: E402


class Lot2DestinationsTests(unittest.TestCase):
    def test_list_removable_drives_filters_only_ready_removable(self):
        with tempfile.TemporaryDirectory() as tmp:
            usb_root = Path(tmp) / "E_DRIVE"
            usb_root.mkdir()
            fixed_root = Path(tmp) / "C_DRIVE"
            fixed_root.mkdir()
            empty_reader = Path(tmp) / "F_EMPTY"

            def fake_drive_type(root):
                if str(root) == str(usb_root):
                    return platform_support.DRIVE_REMOVABLE
                if str(root) == str(empty_reader):
                    return platform_support.DRIVE_REMOVABLE
                return 3  # DRIVE_FIXED

            with mock.patch.object(platform_support, "is_windows", return_value=True), \
                 mock.patch.object(platform_support, "_windows_logical_drives", return_value=[str(fixed_root), str(usb_root), str(empty_reader)]), \
                 mock.patch.object(platform_support, "_windows_drive_type", side_effect=fake_drive_type), \
                 mock.patch.object(platform_support, "_windows_volume_label", return_value="MA_CLE_USB"), \
                 mock.patch.object(platform_support.shutil, "disk_usage", return_value=SimpleNamespace(total=16_000_000_000, free=8_000_000_000)):
                drives = platform_support.list_removable_drives()

            self.assertEqual(len(drives), 1)
            self.assertEqual(drives[0]["label"], "MA_CLE_USB")
            self.assertEqual(drives[0]["path"], str(usb_root / platform_support.APP_FOLDER_NAME))
            self.assertTrue(drives[0]["writable"])
            self.assertEqual(drives[0]["free_bytes"], 8_000_000_000)

    def test_list_removable_drives_empty_on_non_windows(self):
        with mock.patch.object(platform_support, "is_windows", return_value=False):
            self.assertEqual(platform_support.list_removable_drives(), [])

    def test_validate_destination_checks_writable_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "PADESCO Downloader"
            res = platform_support.validate_destination(target)
            self.assertTrue(res["ok"])
            self.assertEqual(res["path"], str(target))
            self.assertGreater(res["free_bytes"], 0)

        self.assertFalse(platform_support.validate_destination("")["ok"])

        with mock.patch.object(platform_support, "is_writable_dir", return_value=False):
            with tempfile.TemporaryDirectory() as tmp:
                res = platform_support.validate_destination(tmp)
                self.assertFalse(res["ok"])
                self.assertIn("protégé", res["error"])

    def test_active_destination_applied_without_silent_fallback(self):
        original = padesco_app.get_active_destination()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                custom = Path(tmp) / "USB_DEST"
                custom.mkdir()
                padesco_app.set_active_destination(custom)
                opts = padesco_app.build_options("video", 720, "mp4", "192")
                self.assertEqual(opts["paths"]["home"], str(custom / "Videos"))
        finally:
            padesco_app.set_active_destination(original)

    def test_run_direct_handles_usb_disconnection_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            class DisconnectingResponse:
                status = 200
                headers = {"Content-Length": "100"}

                def read(self, size=-1):
                    raise OSError(errno.ENODEV, "Device disconnected")

                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

            with mock.patch.object(platform_support, "is_android", return_value=False), \
                 mock.patch.object(padesco_app, "urlopen", return_value=DisconnectingResponse()):
                padesco_app.run_direct("https://example.com/file.bin", folder, "file", ".bin", "original", base_dir=folder)

            self.assertEqual(padesco_app.job["status"], "error")
            self.assertIn("déconnecté", padesco_app.job["message"])
            self.assertFalse((folder / "file.bin").exists())


    def test_pick_folder_windows_uses_powershell_dialog(self):
        fake_proc = SimpleNamespace(returncode=0, stdout="E:\\Videos\\PADESCO\n", stderr="")
        with mock.patch.object(platform_support, "is_android", return_value=False), \
             mock.patch.object(platform_support, "is_windows", return_value=True), \
             mock.patch.object(platform_support.subprocess, "run", return_value=fake_proc) as run_mock:
            chosen = platform_support.pick_folder("C:\\Users\\USER\\Downloads")
            self.assertEqual(chosen, "E:\\Videos\\PADESCO")
            cmd = run_mock.call_args.args[0]
            self.assertEqual(cmd[0], "powershell")
            self.assertIn("-STA", cmd)

    def test_pick_folder_android_raises_clear_error(self):
        with mock.patch.object(platform_support, "is_android", return_value=True):
            with self.assertRaises(RuntimeError):
                platform_support.pick_folder()


if __name__ == "__main__":
    unittest.main()
