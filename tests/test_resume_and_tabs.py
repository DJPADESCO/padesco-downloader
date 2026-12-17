import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tests.test_app_lot1  # noqa: F401, E402
import app as padesco_app  # noqa: E402
import download_engine  # noqa: E402


class ResumeAndTabsTests(unittest.TestCase):
    def test_persistent_state_store_roundtrip_and_playlist_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "padesco_state.json"
            store = download_engine.PersistentStateStore(state_path)
            store.set_last_destination("E:\\PADESCO Downloader")
            store.upsert_job({
                "state_id": "pl-1",
                "job_type": "playlist",
                "title": "Playlist (3 éléments)",
                "urls": ["https://a.test/1", "https://a.test/2", "https://a.test/3"],
                "completed_urls": [],
            })
            store.mark_playlist_url_done("pl-1", "https://a.test/1")

            # Simulate restart / power cut
            reloaded = download_engine.PersistentStateStore(state_path)
            self.assertEqual(reloaded.get_last_destination(), "E:\\PADESCO Downloader")
            jobs = reloaded.list_jobs()
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0]["completed_urls"], ["https://a.test/1"])

            reloaded.remove_job("pl-1")
            self.assertEqual(download_engine.PersistentStateStore(state_path).list_jobs(), [])

    def test_build_options_enables_continuedl_for_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            opts = padesco_app.build_options("video", 720, "original", "192", base_dir=tmp)
            self.assertTrue(opts.get("continuedl"))
            self.assertEqual(opts.get("concurrent_fragment_downloads"), 4)
            self.assertEqual(opts.get("http_chunk_size"), 10 * 1024 * 1024)

    def test_is_server_running_detects_listening_and_closed_port(self):
        with mock.patch.object(padesco_app.socket, "create_connection") as conn_mock:
            conn_mock.return_value.__enter__.return_value = object()
            self.assertTrue(padesco_app.is_server_running("127.0.0.1", 8765))

        with mock.patch.object(padesco_app.socket, "create_connection", side_effect=OSError("refused")):
            self.assertFalse(padesco_app.is_server_running("127.0.0.1", 8765))


if __name__ == "__main__":
    unittest.main()
