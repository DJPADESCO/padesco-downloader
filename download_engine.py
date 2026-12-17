import base64
import hashlib
import json
import os
import queue
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request, urlopen

import platform_support


DEFAULT_SEGMENTS = 4
MIN_SEGMENTED_SIZE = 2 * 1024 * 1024  # 2 Mo
CHUNK_SIZE = 262144  # 256 Ko


class DestinationDisconnectedError(OSError):
    pass


def _parse_server_checksum(headers):
    if not headers:
        return None
    content_md5 = headers.get("Content-MD5")
    if content_md5:
        try:
            raw = base64.b64decode(content_md5.strip(), validate=True)
            if len(raw) == 16:
                return ("md5", raw.hex())
        except Exception:
            pass
    sha256 = headers.get("X-Checksum-Sha256")
    if sha256 and len(sha256.strip()) == 64:
        return ("sha256", sha256.strip().lower())
    digest = headers.get("Digest") or headers.get("Repr-Digest")
    if digest:
        for part in digest.split(","):
            part = part.strip()
            if part.lower().startswith("sha-256="):
                val = part.split("=", 1)[1].strip().strip(": ")
                try:
                    raw = base64.b64decode(val, validate=True)
                    if len(raw) == 32:
                        return ("sha256", raw.hex())
                except Exception:
                    if len(val) == 64:
                        return ("sha256", val.lower())
    return None


def verify_file_checksum(filepath, expected):
    if not expected:
        return True
    algo, expected_hex = expected
    hasher = hashlib.new(algo)
    with open(filepath, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            hasher.update(chunk)
    return hasher.hexdigest().lower() == expected_hex.lower()


def probe_range_support(url, opener=urlopen, timeout=15, min_segmented_size=MIN_SEGMENTED_SIZE):
    try:
        req = Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with opener(req, timeout=timeout) as resp:
            headers = resp.headers
            accept_ranges = (headers.get("Accept-Ranges") or "").strip().lower()
            content_length = headers.get("Content-Length")
            total = int(content_length) if content_length and content_length.isdigit() else 0
            etag = headers.get("ETag")
            last_modified = headers.get("Last-Modified")
            checksum = _parse_server_checksum(headers)
            if accept_ranges != "bytes" or total < min_segmented_size:
                return {
                    "supported": False,
                    "total": total,
                    "etag": etag,
                    "last_modified": last_modified,
                    "checksum": checksum,
                }
    except Exception:
        return {"supported": False, "total": 0, "etag": None, "last_modified": None, "checksum": None}

    # Vérification stricte 206 + Content-Range sur le premier octet
    try:
        probe_req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-0"})
        with opener(probe_req, timeout=timeout) as resp:
            if getattr(resp, "status", None) != 206:
                return {"supported": False, "total": total, "etag": etag, "last_modified": last_modified, "checksum": checksum}
            parsed = platform_support.parse_content_range(resp.headers.get("Content-Range"))
            if not parsed or parsed[0] != 0 or parsed[1] != 0 or parsed[2] != total:
                return {"supported": False, "total": total, "etag": etag, "last_modified": last_modified, "checksum": checksum}
            return {
                "supported": True,
                "total": total,
                "etag": etag,
                "last_modified": last_modified,
                "checksum": checksum,
            }
    except Exception:
        return {"supported": False, "total": total, "etag": etag, "last_modified": last_modified, "checksum": checksum}


def compute_segments(total, num_segments=DEFAULT_SEGMENTS):
    if total <= 0:
        return []
    count = max(1, min(num_segments, total))
    base_size, remainder = divmod(total, count)
    segments = []
    offset = 0
    for idx in range(count):
        size = base_size + (1 if idx < remainder else 0)
        segments.append((offset, offset + size - 1))
        offset += size
    return segments


def _download_single_stream(url, part_path, final_part_path, progress_cb=None, opener=urlopen, timeout=30):
    offset = part_path.stat().st_size if part_path.exists() else 0
    headers = {"User-Agent": "Mozilla/5.0"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    query = Request(url, headers=headers)
    with opener(query, timeout=timeout) as response:
        resumed = False
        range_total = None
        if offset > 0 and response.status == 206:
            parsed_range = platform_support.parse_content_range(response.headers.get("Content-Range"))
            if parsed_range is None:
                raise RuntimeError("En-tête Content-Range manquant ou invalide.")
            start, _, range_total = parsed_range
            if start != offset:
                raise RuntimeError("Content-Range incompatible pour la reprise.")
            resumed = True
        else:
            offset = 0

        content_length = response.headers.get("Content-Length")
        if range_total is not None:
            total = range_total
        elif content_length and content_length.isdigit():
            total = int(content_length) + offset
        else:
            total = 0

        checksum = _parse_server_checksum(response.headers)
        received = offset
        with open(part_path, "ab" if resumed else "wb") as output:
            while chunk := response.read(CHUNK_SIZE):
                output.write(chunk)
                received += len(chunk)
                if progress_cb:
                    pct = min(100, round(received * 100 / total, 1)) if total else 0
                    progress_cb(pct, "Téléchargement")

    if total and received < total:
        raise RuntimeError("téléchargement incomplet")
    if checksum and not verify_file_checksum(part_path, checksum):
        part_path.unlink(missing_ok=True)
        raise RuntimeError("Vérification du checksum échouée.")
    if part_path != final_part_path:
        part_path.replace(final_part_path)
    return received


def download_file_robust(
    url,
    part_path,
    progress_cb=None,
    opener=urlopen,
    num_segments=DEFAULT_SEGMENTS,
    min_segmented_size=MIN_SEGMENTED_SIZE,
):
    part_path = Path(part_path)
    meta_path = Path(str(part_path) + ".meta.json")
    probe = probe_range_support(url, opener=opener, min_segmented_size=min_segmented_size)

    if not probe["supported"] or probe["total"] < min_segmented_size or num_segments <= 1:
        return _download_single_stream(url, part_path, part_path, progress_cb=progress_cb, opener=opener)

    total = probe["total"]
    segments = compute_segments(total, num_segments)
    seg_paths = [Path(f"{part_path}.seg{idx}") for idx in range(len(segments))]

    # Vérifier si une reprise segmentée cohérente existe
    reuse = False
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if (
                meta.get("url") == url
                and meta.get("total") == total
                and meta.get("etag") == probe.get("etag")
                and meta.get("last_modified") == probe.get("last_modified")
                and meta.get("segments") == [list(s) for s in segments]
            ):
                reuse = True
        except Exception:
            reuse = False

    if not reuse:
        for sp in seg_paths:
            sp.unlink(missing_ok=True)
        meta_path.write_text(
            json.dumps({
                "url": url,
                "total": total,
                "etag": probe.get("etag"),
                "last_modified": probe.get("last_modified"),
                "segments": [list(s) for s in segments],
            }),
            encoding="utf-8",
        )

    bytes_lock = threading.Lock()
    seg_received = [0] * len(segments)
    abort_event = threading.Event()

    def report():
        if not progress_cb:
            return
        with bytes_lock:
            done_bytes = sum(seg_received)
        pct = min(100, round(done_bytes * 100 / total, 1))
        progress_cb(pct, "Téléchargement parallèle")

    def download_segment(idx, start, end):
        sp = seg_paths[idx]
        expected_len = end - start + 1
        existing = sp.stat().st_size if sp.exists() else 0
        if existing > expected_len:
            sp.unlink(missing_ok=True)
            existing = 0
        with bytes_lock:
            seg_received[idx] = existing
        if existing == expected_len:
            report()
            return

        req_start = start + existing
        req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={req_start}-{end}"})
        with opener(req, timeout=30) as resp:
            if getattr(resp, "status", None) != 206:
                raise RuntimeError(f"Segment {idx}: réponse HTTP {getattr(resp, 'status', None)} au lieu de 206.")
            parsed = platform_support.parse_content_range(resp.headers.get("Content-Range"))
            if not parsed or parsed[0] != req_start or parsed[1] != end or parsed[2] != total:
                raise RuntimeError(f"Segment {idx}: Content-Range invalide.")
            mode = "ab" if existing > 0 else "wb"
            with open(sp, mode) as out:
                while not abort_event.is_set():
                    chunk = resp.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)
                    with bytes_lock:
                        seg_received[idx] += len(chunk)
                    report()

        if abort_event.is_set():
            raise RuntimeError("Téléchargement interrompu.")
        actual = sp.stat().st_size if sp.exists() else 0
        if actual != expected_len:
            raise RuntimeError(f"Segment {idx} incomplet ({actual}/{expected_len} octets).")

    try:
        with ThreadPoolExecutor(max_workers=len(segments)) as pool:
            futures = [
                pool.submit(download_segment, idx, start, end)
                for idx, (start, end) in enumerate(segments)
            ]
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception as exc:
                    abort_event.set()
                    if platform_support.is_destination_disconnected_error(exc):
                        raise DestinationDisconnectedError(str(exc)) from exc
                    raise
    except Exception:
        raise

    # Vérification et assemblage dans l'ordre exact 0..N-1
    if progress_cb:
        progress_cb(100, "Assemblage des segments...")
    assembled_size = 0
    with open(part_path, "wb") as final_out:
        for idx, (start, end) in enumerate(segments):
            sp = seg_paths[idx]
            expected_len = end - start + 1
            if not sp.is_file() or sp.stat().st_size != expected_len:
                raise RuntimeError(f"Segment {idx} manquant ou taille invalide lors de l'assemblage.")
            with open(sp, "rb") as seg_in:
                while chunk := seg_in.read(CHUNK_SIZE):
                    final_out.write(chunk)
                    assembled_size += len(chunk)

    if assembled_size != total or not part_path.is_file() or part_path.stat().st_size != total:
        part_path.unlink(missing_ok=True)
        raise RuntimeError(f"Taille assemblée incorrecte ({assembled_size}/{total}).")

    if probe.get("checksum") and not verify_file_checksum(part_path, probe["checksum"]):
        part_path.unlink(missing_ok=True)
        raise RuntimeError("Vérification du checksum échouée après assemblage.")

    for sp in seg_paths:
        sp.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)
    return assembled_size


class DownloadQueue:
    def __init__(self, on_state_change=None):
        self._queue = queue.Queue()
        self._lock = threading.Lock()
        self._items = []
        self._counter = 0
        self._active_id = None
        self._on_state_change = on_state_change
        self._worker = threading.Thread(target=self._run_loop, daemon=True)
        self._worker.start()

    def enqueue(self, title, task_fn):
        with self._lock:
            self._counter += 1
            job_id = self._counter
            item = {
                "id": job_id,
                "title": title,
                "status": "queued",
                "percent": 0,
                "message": "En file d'attente...",
            }
            self._items.append(item)
            queued_ahead = sum(1 for it in self._items if it["status"] in ("queued", "downloading", "processing")) - 1
        self._queue.put((job_id, task_fn))
        self._sync_global_state()
        return job_id, max(0, queued_ahead)

    def update(self, job_id, **fields):
        with self._lock:
            for item in self._items:
                if item["id"] == job_id:
                    item.update(fields)
                    break
        self._sync_global_state()

    def snapshot(self):
        with self._lock:
            items_copy = [dict(it) for it in self._items[-20:]]
            active = None
            if self._active_id is not None:
                for it in self._items:
                    if it["id"] == self._active_id:
                        active = dict(it)
                        break
            if active is None and self._items:
                active = dict(self._items[-1])
            if active is None:
                active = {"status": "idle", "percent": 0, "message": ""}
            active["queue"] = items_copy
            active["queued_count"] = sum(1 for it in self._items if it["status"] == "queued")
            return active

    def is_busy(self):
        with self._lock:
            return any(it["status"] in ("queued", "downloading", "processing") for it in self._items)

    def clear_finished(self):
        with self._lock:
            self._items = [it for it in self._items if it["status"] in ("queued", "downloading", "processing")]
            if self._active_id is not None and not any(it["id"] == self._active_id for it in self._items):
                self._active_id = None
        self._sync_global_state()

    def _sync_global_state(self):
        if self._on_state_change:
            self._on_state_change(self.snapshot())

    def _run_loop(self):
        while True:
            job_id, task_fn = self._queue.get()
            with self._lock:
                self._active_id = job_id
                for item in self._items:
                    if item["id"] == job_id:
                        item.update(status="downloading", percent=0, message="Démarrage...")
                        break
            self._sync_global_state()
            try:
                task_fn(job_id)
            except Exception:
                self.update(job_id, status="error", message="Erreur inattendue lors du téléchargement.")
            finally:
                with self._lock:
                    if self._active_id == job_id:
                        self._active_id = None
                self._sync_global_state()
                self._queue.task_done()


class PersistentStateStore:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._data = {"jobs": [], "last_destination": None}
        self._load()

    def _load(self):
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                jobs = raw.get("jobs")
                self._data["jobs"] = jobs if isinstance(jobs, list) else []
                last_dest = raw.get("last_destination")
                self._data["last_destination"] = str(last_dest) if last_dest else None
        except Exception:
            self._data = {"jobs": [], "last_destination": None}

    def _save_locked(self):
        tmp = Path(str(self.path) + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def get_last_destination(self):
        with self._lock:
            return self._data.get("last_destination")

    def set_last_destination(self, path):
        with self._lock:
            self._data["last_destination"] = str(path) if path else None
            self._save_locked()

    def list_jobs(self):
        with self._lock:
            return [dict(j) for j in self._data["jobs"]]

    def upsert_job(self, record):
        key = record.get("state_id")
        if not key:
            return
        with self._lock:
            for idx, existing in enumerate(self._data["jobs"]):
                if existing.get("state_id") == key:
                    self._data["jobs"][idx] = dict(record)
                    break
            else:
                self._data["jobs"].append(dict(record))
            self._save_locked()

    def mark_playlist_url_done(self, state_id, url):
        with self._lock:
            for existing in self._data["jobs"]:
                if existing.get("state_id") == state_id:
                    done = existing.setdefault("completed_urls", [])
                    if url not in done:
                        done.append(url)
                    self._save_locked()
                    return

    def remove_job(self, state_id):
        with self._lock:
            self._data["jobs"] = [j for j in self._data["jobs"] if j.get("state_id") != state_id]
            self._save_locked()

    def clear_jobs(self):
        with self._lock:
            self._data["jobs"] = []
            self._save_locked()
