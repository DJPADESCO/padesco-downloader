import ipaddress
import mimetypes
import re
import shutil
import socket
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

if sys.platform == "win32" and __name__ == "__main__":
    _venv_py = Path(__file__).resolve().parent / ".venv" / "Scripts" / "python.exe"
    if _venv_py.is_file() and Path(sys.executable).resolve() != _venv_py.resolve():
        raise SystemExit(subprocess.call([str(_venv_py), *sys.argv]))

try:
    import yt_dlp
    from flask import Flask, jsonify, render_template, request
except ModuleNotFoundError as _missing:
    raise SystemExit(
        f"Module manquant ({_missing.name}). Lance d'abord install.bat puis utilise : pdl"
    ) from None

import download_engine
import platform_support

app = Flask(__name__)


def is_public(url):
    host = urlparse(url).hostname
    if not host:
        return False
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, None)}
    except OSError:
        return False
    return bool(addresses) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/sw.js")
def service_worker():
    app.logger.warning("sw.js demandé, origine : %s", request.headers.get("Referer") or request.headers.get("User-Agent"))
    return "", 204


def probe_file(url):
    try:
        head = Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(head, timeout=15) as response:
            headers = response.headers
            final_url = response.geturl()
    except Exception:
        return None
    if not is_public(final_url):
        raise ValueError("adresse non publique")
    kind = headers.get_content_type()
    if kind == "text/html" or "mpegurl" in kind or "dash+xml" in kind:
        return None
    name = headers.get_filename() or unquote(urlparse(final_url).path.rsplit("/", 1)[-1])
    size = headers.get("Content-Length")
    return {
        "type": "file",
        "title": name or "fichier",
        "mime": kind,
        "size": int(size) if size and size.isdigit() else None,
    }


def probe_media(url):
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist",
        "socket_timeout": 20,
    }
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=False)
    platform = info.get("extractor_key")
    if info.get("entries") is not None:
        entries = [entry for entry in info["entries"] if entry and str(entry.get("url") or entry.get("webpage_url") or "").startswith("http")]
        return {
            "type": "playlist",
            "title": info.get("title") or "Playlist",
            "platform": platform,
            "count": len(entries),
            "entries": [{"title": entry.get("title") or "Sans titre", "url": entry.get("url") or entry.get("webpage_url")} for entry in entries],
        }
    formats = info.get("formats") or [info]
    heights = {f["height"] for f in formats if f.get("height") and f.get("vcodec") != "none"}
    sound = [f for f in formats if f.get("acodec") != "none"]
    native = {f.get("ext") for f in sound if f.get("vcodec") == "none"}
    audio = []
    if sound:
        if "m4a" in native:
            audio.append("M4A")
        audio.append("MP3" if "mp3" in native else "MP3 (conversion)")
    return {
        "type": "video",
        "title": info.get("title") or "Sans titre",
        "platform": platform,
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "qualities": sorted(heights, reverse=True),
        "details": video_details(formats, heights),
        "audio": audio,
    }


SERVER_PORT = platform_support.DEFAULT_PORT


@app.before_request
def check_host():
    if not platform_support.is_local_host(request.host, SERVER_PORT):
        return jsonify(error="Accès refusé."), 403


@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json(silent=True)
    url = data.get("url") if isinstance(data, dict) else None
    if not isinstance(url, str):
        return jsonify(error="Lien manquant."), 400
    url = url.strip()
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return jsonify(error="Le lien n'est pas valide."), 400
    if not is_public(url):
        return jsonify(error="Ce lien n'est pas autorisé."), 400
    try:
        return jsonify(probe_file(url) or probe_media(url))
    except yt_dlp.utils.DownloadError:
        return jsonify(error="Contenu non pris en charge ou inaccessible."), 422
    except Exception:
        app.logger.exception("analyze")
        return jsonify(error="L'analyse a échoué."), 500


STATE_FILE = Path(__file__).resolve().parent / "padesco_state.json"
state_store = download_engine.PersistentStateStore(STATE_FILE)

DEFAULT_DOSSIER = platform_support.get_download_dir()
_saved_dest = state_store.get_last_destination()
if _saved_dest and platform_support.validate_destination(_saved_dest)["ok"]:
    DOSSIER = Path(_saved_dest)
else:
    DOSSIER = DEFAULT_DOSSIER
dest_lock = threading.Lock()
VIDEO_FORMATS = ("original", "mp4", "mkv", "avi")
AUDIO_FORMATS = ("original", "mp3", "m4a", "aac", "opus", "vorbis", "flac", "wav")
BITRATES = ("128", "192", "320")
job = {"status": "idle", "percent": 0, "message": "", "queue": [], "queued_count": 0}


def _sync_job(snapshot):
    job.clear()
    job.update(snapshot)


download_queue = download_engine.DownloadQueue(on_state_change=_sync_job)


def get_active_destination():
    with dest_lock:
        return Path(DOSSIER)


def set_active_destination(new_path):
    global DOSSIER
    with dest_lock:
        DOSSIER = Path(new_path)
        state_store.set_last_destination(DOSSIER)
        return DOSSIER


@app.route("/destinations", methods=["GET", "POST"])
def destinations():
    if request.method == "POST":
        if download_queue.is_busy():
            return jsonify(error="Impossible de changer de destination pendant un téléchargement."), 409
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify(error="Demande invalide."), 400
        target = DEFAULT_DOSSIER if data.get("default") is True else data.get("path")
        status = platform_support.validate_destination(target)
        if not status["ok"]:
            return jsonify(error=status["error"]), 400
        active = set_active_destination(status["path"])
    else:
        active = get_active_destination()
        status = platform_support.validate_destination(active)

    return jsonify(
        current=str(active),
        default=str(DEFAULT_DOSSIER),
        is_default=str(active) == str(DEFAULT_DOSSIER),
        status=status,
        removable_drives=platform_support.list_removable_drives(),
    )


@app.route("/destinations/browse", methods=["POST"])
def browse_destination():
    if download_queue.is_busy():
        return jsonify(error="Impossible de changer de destination pendant un téléchargement."), 409
    current = get_active_destination()
    try:
        picked = platform_support.pick_folder(str(current))
    except Exception as error:
        app.logger.exception("browse_destination")
        return jsonify(error=str(error)), 500
    if not picked:
        return jsonify(
            cancelled=True,
            current=str(current),
            default=str(DEFAULT_DOSSIER),
            is_default=str(current) == str(DEFAULT_DOSSIER),
            status=platform_support.validate_destination(current),
            removable_drives=platform_support.list_removable_drives(),
        )
    status = platform_support.validate_destination(picked)
    if not status["ok"]:
        return jsonify(error=status["error"]), 400
    active = set_active_destination(status["path"])
    return jsonify(
        cancelled=False,
        current=str(active),
        default=str(DEFAULT_DOSSIER),
        is_default=str(active) == str(DEFAULT_DOSSIER),
        status=status,
        removable_drives=platform_support.list_removable_drives(),
    )


@app.route("/queue/clear", methods=["POST"])
def clear_queue():
    download_queue.clear_finished()
    return jsonify(download_queue.snapshot())


def requires_ffmpeg(kind, fmt):
    if kind == "image":
        return fmt != "original"
    if kind == "audio":
        return fmt != "original"
    if kind == "video":
        return fmt in ("mp4", "mkv", "avi")
    return False


def build_options(kind, quality, fmt, bitrate, base_dir=None):
    target_dir = Path(base_dir) if base_dir is not None else get_active_destination()
    folder = target_dir / ("Videos" if kind == "video" else "Audios")
    ffmpeg_path = platform_support.find_ffmpeg()
    options = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "windowsfilenames": True,
        "continuedl": True,
        "concurrent_fragment_downloads": 4,
        "http_chunk_size": 10 * 1024 * 1024,
        "socket_timeout": 20,
        "paths": {"home": str(folder)},
        "postprocessors": [],
    }
    if ffmpeg_path:
        options["ffmpeg_location"] = str(Path(ffmpeg_path).parent)
    if kind == "video":
        limit = f"[height<={quality}]" if quality else ""
        options["format"] = f"bv*{limit}+ba/b{limit}"
        options["outtmpl"] = "%(title).80B [%(id)s] %(height)sp.%(ext)s"
        if fmt == "mp4":
            options["format_sort"] = ["res", "vcodec:h264", "acodec:m4a"]
        if fmt in ("mp4", "mkv"):
            options["merge_output_format"] = fmt
            options["postprocessors"].append({"key": "FFmpegVideoRemuxer", "preferedformat": fmt})
        if fmt == "avi":
            options["postprocessors"].append({"key": "FFmpegVideoConvertor", "preferedformat": "avi"})
    else:
        preferred = {"m4a": "bestaudio[ext=m4a]/", "opus": "bestaudio[acodec=opus]/"}.get(fmt, "")
        options["format"] = preferred + "bestaudio/best"
        suffix = f" {bitrate}k" if fmt == "mp3" else ""
        options["outtmpl"] = "%(title).80B [%(id)s]" + suffix + ".%(ext)s"
        if fmt != "original":
            extract = {"key": "FFmpegExtractAudio", "preferredcodec": fmt}
            if fmt == "mp3":
                extract["preferredquality"] = bitrate
            options["postprocessors"].append(extract)
    if ffmpeg_path and fmt != "original":
        options["postprocessors"].append({"key": "FFmpegMetadata"})
    return options


def run_download(url, options, base_dir=None, job_id=None, state_id=None):
    active_dir = Path(base_dir) if base_dir is not None else get_active_destination()

    def _update(**fields):
        if job_id is not None:
            download_queue.update(job_id, **fields)
        else:
            job.update(**fields)

    def on_progress(data):
        if data["status"] != "downloading":
            return
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        part = "audio" if data.get("info_dict", {}).get("vcodec") == "none" else "vidéo"
        fields = {"status": "downloading", "message": f"Téléchargement {part}"}
        if total:
            fields["percent"] = min(100, round(data.get("downloaded_bytes", 0) * 100 / total, 1))
        _update(**fields)

    def on_process(data):
        if data["status"] == "started":
            _update(status="processing", percent=100, message="Traitement du fichier...")

    options["progress_hooks"] = [on_progress]
    options["postprocessor_hooks"] = [on_process]
    platform_support.acquire_wake_lock(app.logger)
    try:
        dest_status = platform_support.validate_destination(active_dir)
        if not dest_status["ok"]:
            raise OSError(dest_status["error"])
        Path(options["paths"]["home"]).mkdir(parents=True, exist_ok=True)
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
        done = info.get("requested_downloads") or [{}]
        path = done[0].get("filepath")
        if not path or not Path(path).is_file() or Path(path).stat().st_size == 0:
            raise RuntimeError("fichier final introuvable")
        platform_support.scan_media(path, app.logger)
        if state_id:
            state_store.remove_job(state_id)
        _update(status="done", percent=100, message=platform_support.format_saved_path(path, active_dir))
    except Exception as error:
        app.logger.exception("download")
        if platform_support.is_destination_disconnected_error(error) or not platform_support.validate_destination(active_dir)["ok"]:
            _update(status="error", message="Destination inaccessible ou clé USB retirée pendant le téléchargement. Rebranche la clé et relance.")
        elif "ffmpeg" in str(error).lower() and not platform_support.is_ffmpeg_available():
            _update(status="error", message=platform_support.ffmpeg_missing_message())
        else:
            _update(status="error", message=f"Le téléchargement a échoué. {platform_support.error_details_hint()}")
    finally:
        platform_support.release_wake_lock(app.logger)


def video_details(formats, heights):
    sound = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") != "none"]
    audio = max(sound, key=lambda f: f.get("abr") or 0, default={})
    audio_size = audio.get("filesize") or audio.get("filesize_approx") or 0
    rows = []
    for height in sorted(heights, reverse=True):
        matches = [f for f in formats if f.get("height") == height and f.get("vcodec") != "none"]
        best = max(matches, key=lambda f: (f.get("fps") or 0, f.get("tbr") or 0))
        size = best.get("filesize") or best.get("filesize_approx")
        if size and best.get("acodec") == "none":
            size += audio_size
        rows.append({
            "height": height,
            "fps": best.get("fps"),
            "codec": (best.get("vcodec") or "").split(".")[0] or None,
            "bitrate": best.get("tbr"),
            "size": size,
        })
    return {"video": rows, "audio": {"codec": audio.get("acodec"), "bitrate": audio.get("abr")}}


def run_direct(source, folder, stem, extension, fmt, base_dir=None, job_id=None, state_id=None):
    active_dir = Path(base_dir) if base_dir is not None else get_active_destination()
    final_extension = extension if fmt == "original" else "." + fmt
    final = folder / (stem + final_extension)
    part = folder / (stem + extension + ".part")
    converted = folder / (stem + ".tmp" + final_extension)

    def _update(**fields):
        if job_id is not None:
            download_queue.update(job_id, **fields)
        else:
            job.update(**fields)

    def _progress(pct, msg):
        _update(status="downloading", percent=pct, message=msg)

    platform_support.acquire_wake_lock(app.logger)
    try:
        dest_status = platform_support.validate_destination(active_dir)
        if not dest_status["ok"]:
            raise download_engine.DestinationDisconnectedError(dest_status["error"])
        folder.mkdir(parents=True, exist_ok=True)
        if final.exists():
            if state_id:
                state_store.remove_job(state_id)
            _update(status="done", percent=100, message=f"Déjà présent : {platform_support.format_saved_path(final, active_dir)}")
            return

        download_engine.download_file_robust(source, part, progress_cb=_progress, opener=urlopen)

        same = final_extension == extension or {final_extension, extension} == {".jpg", ".jpeg"}
        if same or fmt == "original":
            part.replace(final)
        else:
            ffmpeg_path = platform_support.find_ffmpeg()
            if not ffmpeg_path:
                raise RuntimeError(platform_support.ffmpeg_missing_message())
            _update(status="processing", percent=100, message="Conversion de l'image...")
            quality = ["-q:v", "2"] if fmt == "jpg" else []
            subprocess.run([ffmpeg_path, "-loglevel", "error", "-y", "-i", str(part), "-frames:v", "1", *quality, str(converted)], check=True, timeout=600)
            converted.replace(final)
            part.unlink(missing_ok=True)

        if not final.is_file() or final.stat().st_size == 0:
            raise RuntimeError("fichier final introuvable")
        platform_support.scan_media(final, app.logger)
        if state_id:
            state_store.remove_job(state_id)
        _update(status="done", percent=100, message=platform_support.format_saved_path(final, active_dir))
    except Exception as error:
        app.logger.exception("direct")
        if getattr(error, "code", None) == 416:
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
        if (
            isinstance(error, download_engine.DestinationDisconnectedError)
            or platform_support.is_destination_disconnected_error(error)
            or not platform_support.validate_destination(active_dir)["ok"]
        ):
            _update(status="error", message="Clé USB ou dossier de destination déconnecté. Rebranche la clé puis relance pour reprendre.")
        elif "FFmpeg" in str(error) or "checksum" in str(error).lower():
            _update(status="error", message=str(error))
        else:
            _update(status="error", message="Le téléchargement a échoué. Relance pour reprendre.")
    finally:
        try:
            converted.unlink(missing_ok=True)
        except OSError:
            pass
        platform_support.release_wake_lock(app.logger)


def start_direct(data):
    url = str(data.get("url", "")).strip()
    kind = data.get("kind")
    fmt = data.get("format", "original")
    allowed = ("original", "jpg", "png") if kind == "image" else ("original",)
    if urlparse(url).scheme not in ("http", "https") or fmt not in allowed or not is_public(url):
        return jsonify(error="Demande invalide."), 400
    if requires_ffmpeg(kind, fmt) and not platform_support.is_ffmpeg_available():
        return jsonify(error=platform_support.ffmpeg_missing_message()), 422
    active_dir = get_active_destination()
    dest_status = platform_support.validate_destination(active_dir)
    if not dest_status["ok"]:
        app.logger.warning("destination refusee (%s): %s", active_dir, dest_status["error"])
        return jsonify(error=dest_status["error"]), 400
    try:
        found = probe_file(url)
        if kind == "image" and not (found and found["mime"].startswith("image/")):
            if found:
                return jsonify(error="Ce lien n'est pas une image."), 400
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True, "extract_flat": "in_playlist"}) as downloader:
                info = downloader.extract_info(url, download=False)
            source = info.get("thumbnail")
            found = probe_file(source) if source else None
            if not found:
                return jsonify(error="Aucune image disponible pour ce lien."), 422
            name = f"{(info.get('title') or 'image')[:60]} [{info.get('id')}]"
            extension = mimetypes.guess_extension(found["mime"]) or ".jpg"
        elif found:
            source = url
            name = Path(found["title"]).stem
            extension = Path(found["title"]).suffix.lower() or mimetypes.guess_extension(found["mime"]) or ".bin"
        else:
            return jsonify(error="Ce lien n'est pas un fichier direct."), 400
        stem = platform_support.sanitize_filename_stem(name)
        extension = re.sub(r"[^.a-z0-9]", "", extension)[:10] or ".bin"
        folder = active_dir / ("Images" if kind == "image" else "Documents")
        folder.mkdir(parents=True, exist_ok=True)
        size = found["size"] or 0
        if size * 2.2 > shutil.disk_usage(folder).free:
            return jsonify(error="Espace de stockage insuffisant."), 507
        if size > 500 * 1024 * 1024 and data.get("confirmed") is not True:
            return jsonify(confirm=[f"Fichier volumineux : environ {round(size / 1048576)} Mo."])
        state_id = uuid.uuid4().hex
        state_store.upsert_job({
            "state_id": state_id,
            "job_type": "direct",
            "title": f"{stem}{extension}",
            "source": source,
            "folder": str(folder),
            "stem": stem,
            "extension": extension,
            "format": fmt,
            "base_dir": str(active_dir),
        })
        job_id, position = download_queue.enqueue(
            f"{stem}{extension}",
            lambda jid, sid=state_id: run_direct(source, folder, stem, extension, fmt, active_dir, job_id=jid, state_id=sid),
        )
        return jsonify(started=True, queued=position > 0, job_id=job_id, position=position), 202
    except Exception:
        app.logger.exception("direct")
        return jsonify(error="Impossible de préparer le téléchargement."), 500


MIN_FREE_MARGIN_BYTES = 1024 ** 3


def _estimate_media_size(info, fmt):
    if not isinstance(info, dict):
        return 0
    parts = info.get("requested_formats") or [info]
    size = sum((p.get("filesize") or p.get("filesize_approx") or 0) for p in parts)
    if fmt in ("wav", "flac"):
        size = max(size, int((info.get("duration") or 0) * 192000))
    return size


def run_playlist(urls, kind, quality, fmt, bitrate, base_dir=None, job_id=None, state_id=None):
    active_dir = Path(base_dir) if base_dir is not None else get_active_destination()

    def _update(**fields):
        if job_id is not None:
            download_queue.update(job_id, **fields)
        else:
            job.update(**fields)

    platform_support.acquire_wake_lock(app.logger)
    finished = 0
    disconnected = False
    stopped_low_space = False
    try:
        for index, url in enumerate(urls, 1):
            dest_check = platform_support.validate_destination(active_dir)
            if not dest_check["ok"]:
                disconnected = True
                break
            free_bytes = dest_check.get("free_bytes", 0)
            if free_bytes <= MIN_FREE_MARGIN_BYTES:
                stopped_low_space = True
                break
            prefix = f"{index}/{len(urls)}"
            options = build_options(kind, quality, fmt, bitrate, base_dir=active_dir)
            Path(options["paths"]["home"]).mkdir(parents=True, exist_ok=True)

            def on_progress(data, prefix=prefix):
                if data["status"] != "downloading":
                    return
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                fields = {"status": "downloading", "message": f"Téléchargement {prefix}"}
                if total:
                    fields["percent"] = min(100, round(data.get("downloaded_bytes", 0) * 100 / total, 1))
                _update(**fields)

            def on_process(data, prefix=prefix):
                if data["status"] == "started":
                    _update(status="processing", percent=100, message=f"Traitement {prefix}")

            options["progress_hooks"] = [on_progress]
            options["postprocessor_hooks"] = [on_process]
            try:
                with yt_dlp.YoutubeDL(options) as downloader:
                    preview = downloader.extract_info(url, download=False)
                    est_size = _estimate_media_size(preview, fmt)
                    if est_size and (free_bytes - est_size) < MIN_FREE_MARGIN_BYTES:
                        stopped_low_space = True
                        break
                    info = downloader.extract_info(url, download=True)
                path = (info.get("requested_downloads") or [{}])[0].get("filepath")
                if not path or not Path(path).is_file() or Path(path).stat().st_size == 0:
                    raise RuntimeError("fichier final introuvable")
                platform_support.scan_media(path, app.logger)
                if state_id:
                    state_store.mark_playlist_url_done(state_id, url)
                finished += 1
            except Exception as error:
                app.logger.exception("playlist")
                if platform_support.is_destination_disconnected_error(error) or not platform_support.validate_destination(active_dir)["ok"]:
                    disconnected = True
                    break
        if disconnected:
            _update(status="error", message=f"Clé USB ou destination déconnectée ({finished} sur {len(urls)} terminé(s)). Rebranche la clé et relance.")
        elif stopped_low_space:
            _update(status="error", message=f"Arrêt par sécurité (marge de 1 Go atteinte) : {finished} sur {len(urls)} élément(s) enregistré(s) sans corruption.")
        elif finished:
            if state_id and finished == len(urls):
                state_store.remove_job(state_id)
            _update(status="done", percent=100, message=f"{finished} sur {len(urls)} élément(s)")
        else:
            _update(status="error", message="Aucun élément n'a pu être téléchargé.")
    finally:
        platform_support.release_wake_lock(app.logger)


def start_playlist(data):
    urls = data.get("urls")
    kind = data.get("kind")
    fmt = data.get("format", "original")
    bitrate = str(data.get("bitrate", "192"))
    quality = data.get("quality")
    allowed = {"video": VIDEO_FORMATS, "audio": AUDIO_FORMATS}
    if not urls:
        return jsonify(error="Aucun élément sélectionné dans la playlist."), 400
    if len(urls) > 500:
        return jsonify(error=f"Trop d'éléments ({len(urls)}). Maximum : 500 éléments par lot."), 400
    if (kind not in allowed or fmt not in allowed[kind] or bitrate not in BITRATES
            or not (quality is None or type(quality) is int and 0 < quality <= 8640)
            or not all(isinstance(u, str) and urlparse(u.strip()).scheme in ("http", "https") for u in urls)):
        app.logger.warning("start_playlist 400: kind=%r fmt=%r bitrate=%r quality=%r count=%d", kind, fmt, bitrate, quality, len(urls))
        return jsonify(error="Demande invalide."), 400
    if requires_ffmpeg(kind, fmt) and not platform_support.is_ffmpeg_available():
        return jsonify(error=platform_support.ffmpeg_missing_message()), 422
    urls = list(dict.fromkeys(u.strip() for u in urls))
    if not all(is_public(u) for u in urls):
        return jsonify(error="Ce lien n'est pas autorisé."), 400
    active_dir = get_active_destination()
    dest_status = platform_support.validate_destination(active_dir)
    if not dest_status["ok"]:
        app.logger.warning("destination refusee (%s): %s", active_dir, dest_status["error"])
        return jsonify(error=dest_status["error"]), 400
    folder = active_dir / ("Videos" if kind == "video" else "Audios")
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < 1024 ** 3:
        return jsonify(error="Espace de stockage insuffisant."), 507
    warnings = []
    free_gb = round(shutil.disk_usage(folder).free / (1024 ** 3), 1)
    if len(urls) > 10:
        warnings.append(f"{len(urls)} éléments · Espace libre : {free_gb} Go (arrêt automatique s'il reste moins de 1 Go).")
    if kind == "video" and (quality is None or quality > 1080):
        warnings.append("Au-dessus de 1080p, certains lecteurs peuvent avoir du mal.")
    if warnings and data.get("confirmed") is not True:
        return jsonify(confirm=warnings)
    try:
        state_id = uuid.uuid4().hex
        state_store.upsert_job({
            "state_id": state_id,
            "job_type": "playlist",
            "title": f"Playlist ({len(urls)} éléments)",
            "urls": urls,
            "completed_urls": [],
            "kind": kind,
            "quality": quality,
            "format": fmt,
            "bitrate": bitrate,
            "base_dir": str(active_dir),
        })
        job_id, position = download_queue.enqueue(
            f"Playlist ({len(urls)} éléments)",
            lambda jid, sid=state_id: run_playlist(urls, kind, quality, fmt, bitrate, active_dir, job_id=jid, state_id=sid),
        )
    except Exception:
        app.logger.exception("playlist")
        return jsonify(error="Impossible de préparer le téléchargement."), 500
    return jsonify(started=True, queued=position > 0, job_id=job_id, position=position), 202


@app.route("/download", methods=["POST"])
def download():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Demande invalide."), 400
    if data.get("kind") in ("image", "file"):
        return start_direct(data)
    if isinstance(data.get("urls"), list):
        return start_playlist(data)
    url = str(data.get("url", "")).strip()
    kind = data.get("kind")
    fmt = data.get("format", "original")
    bitrate = str(data.get("bitrate", "192"))
    quality = data.get("quality")
    allowed = {"video": VIDEO_FORMATS, "audio": AUDIO_FORMATS}
    if (urlparse(url).scheme not in ("http", "https") or not is_public(url) or kind not in ("video", "audio")
            or fmt not in allowed[kind] or bitrate not in BITRATES
            or not (quality is None or type(quality) is int and 0 < quality <= 8640)):
        app.logger.warning("download 400: url=%r kind=%r fmt=%r bitrate=%r quality=%r", url, kind, fmt, bitrate, quality)
        return jsonify(error="Demande invalide."), 400
    if requires_ffmpeg(kind, fmt) and not platform_support.is_ffmpeg_available():
        return jsonify(error=platform_support.ffmpeg_missing_message()), 422
    active_dir = get_active_destination()
    dest_status = platform_support.validate_destination(active_dir)
    if not dest_status["ok"]:
        app.logger.warning("destination refusee (%s): %s", active_dir, dest_status["error"])
        return jsonify(error=dest_status["error"]), 400
    try:
        options = build_options(kind, quality, fmt, bitrate, base_dir=active_dir)
        Path(options["paths"]["home"]).mkdir(parents=True, exist_ok=True)
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=False)
        if info.get("entries") is not None:
            return jsonify(error="Les playlists ne sont pas encore prises en charge."), 400
        parts = info.get("requested_formats") or [info]
        size = sum(p.get("filesize") or p.get("filesize_approx") or 0 for p in parts)
        if fmt in ("wav", "flac"):
            size = max(size, int((info.get("duration") or 0) * 192000))
        if size * 2.2 > shutil.disk_usage(active_dir).free:
            return jsonify(error="Espace de stockage insuffisant."), 507
        warnings = []
        if size > 500 * 1024 * 1024:
            warnings.append(f"Fichier volumineux : environ {round(size / 1048576)} Mo.")
        if kind == "video" and max((p.get("height") or 0 for p in parts), default=0) > 1080:
            warnings.append("Au-dessus de 1080p, certains lecteurs peuvent avoir du mal.")
        if fmt == "avi":
            warnings.append("La conversion en AVI peut être longue et réduire la qualité.")
        if warnings and data.get("confirmed") is not True:
            return jsonify(confirm=warnings)
        title = info.get("title") or ("Vidéo" if kind == "video" else "Audio")
        state_id = uuid.uuid4().hex
        state_store.upsert_job({
            "state_id": state_id,
            "job_type": "media",
            "title": title,
            "url": url,
            "kind": kind,
            "quality": quality,
            "format": fmt,
            "bitrate": bitrate,
            "base_dir": str(active_dir),
        })
        job_id, position = download_queue.enqueue(
            title,
            lambda jid, sid=state_id: run_download(url, options, active_dir, job_id=jid, state_id=sid),
        )
        return jsonify(started=True, queued=position > 0, job_id=job_id, position=position), 202
    except Exception:
        app.logger.exception("download")
        return jsonify(error="Impossible de préparer le téléchargement."), 500


def _pending_jobs_for_ui():
    if download_queue.is_busy():
        return []
    return state_store.list_jobs()


@app.route("/progress")
def progress():
    snap = download_queue.snapshot()
    pending = _pending_jobs_for_ui()
    snap["pending_count"] = len(pending)
    snap["pending"] = [
        {
            "state_id": item.get("state_id"),
            "title": item.get("title") or "Téléchargement",
            "job_type": item.get("job_type"),
            "remaining": len([u for u in item.get("urls", []) if u not in item.get("completed_urls", [])]) if item.get("job_type") == "playlist" else 1,
        }
        for item in pending
    ]
    return jsonify(snap)


@app.route("/resume", methods=["POST"])
def resume_pending():
    if download_queue.is_busy():
        return jsonify(error="Des téléchargements sont déjà en cours."), 409
    pending = state_store.list_jobs()
    if not pending:
        return jsonify(resumed=0, message="Aucun téléchargement interrompu à reprendre.")
    resumed = 0
    for item in pending:
        sid = item.get("state_id")
        jtype = item.get("job_type")
        base_dir = Path(item.get("base_dir") or get_active_destination())
        if jtype == "direct":
            folder = Path(item["folder"])
            download_queue.enqueue(
                item.get("title") or "Fichier",
                lambda jid, it=item, f=folder, bd=base_dir, s=sid: run_direct(
                    it["source"], f, it["stem"], it["extension"], it.get("format", "original"), bd, job_id=jid, state_id=s
                ),
            )
            resumed += 1
        elif jtype == "playlist":
            done_set = set(item.get("completed_urls") or [])
            remaining = [u for u in item.get("urls", []) if u not in done_set]
            if not remaining:
                state_store.remove_job(sid)
                continue
            download_queue.enqueue(
                f"Reprise ({len(remaining)} restants)",
                lambda jid, it=item, rem=remaining, bd=base_dir, s=sid: run_playlist(
                    rem, it["kind"], it.get("quality"), it.get("format", "original"), it.get("bitrate", "192"), bd, job_id=jid, state_id=s
                ),
            )
            resumed += 1
        elif jtype == "media":
            opts = build_options(item["kind"], item.get("quality"), item.get("format", "original"), item.get("bitrate", "192"), base_dir=base_dir)
            download_queue.enqueue(
                item.get("title") or "Média",
                lambda jid, it=item, o=opts, bd=base_dir, s=sid: run_download(
                    it["url"], o, bd, job_id=jid, state_id=s
                ),
            )
            resumed += 1
    return jsonify(started=True, resumed=resumed), 202


@app.route("/resume/clear", methods=["POST"])
def clear_pending():
    if download_queue.is_busy():
        return jsonify(error="Des téléchargements sont déjà en cours."), 409
    state_store.clear_jobs()
    return jsonify(cleared=True)


def open_browser():
    platform_support.open_browser(f"http://{platform_support.DEFAULT_HOST}:{SERVER_PORT}")


def is_server_running(host=platform_support.DEFAULT_HOST, port=SERVER_PORT):
    try:
        with socket.create_connection((host, port), timeout=0.6):
            return True
    except OSError:
        return False


if __name__ == "__main__":
    if is_server_running():
        print(f"PADESCO Downloader tourne déjà sur http://{platform_support.DEFAULT_HOST}:{SERVER_PORT} — réutilise l'onglet déjà ouvert.")
        raise SystemExit(0)
    if "--no-browser" not in sys.argv:
        timer = threading.Timer(3, open_browser)
        timer.daemon = True
        timer.start()
    app.run(host=platform_support.DEFAULT_HOST, port=SERVER_PORT, debug=False)
