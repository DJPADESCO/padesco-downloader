import errno
import os
import platform
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
APP_FOLDER_NAME = "PADESCO Downloader"
DRIVE_REMOVABLE = 2


def is_windows():
    return sys.platform == "win32" or os.name == "nt" or platform.system() == "Windows"


def is_android():
    if is_windows():
        return False
    if os.environ.get("TERMUX_VERSION"):
        return True
    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix:
        return True
    if Path("/data/data/com.termux").exists():
        return True
    return "android" in sys.platform.lower()


def get_platform():
    if is_windows():
        return "windows"
    if is_android():
        return "android"
    return "other"


def _windows_downloads_dir():
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", wintypes.BYTE * 8),
                ]

            # FOLDERID_Downloads = {374DE290-123F-4565-9164-39C4925E467B}
            folder_id = GUID(
                0x374DE290,
                0x123F,
                0x4565,
                (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B),
            )
            path_ptr = ctypes.c_wchar_p()
            hr = ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(folder_id), 0, None, ctypes.byref(path_ptr)
            )
            if hr == 0 and path_ptr.value:
                try:
                    return Path(path_ptr.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(path_ptr)
        except Exception:
            pass
    return Path.home() / "Downloads"


def get_default_download_dir():
    if is_android():
        return Path.home() / "storage" / "downloads" / APP_FOLDER_NAME
    if is_windows():
        return _windows_downloads_dir() / APP_FOLDER_NAME
    return Path.home() / "Downloads" / APP_FOLDER_NAME


def get_download_dir():
    configured = os.environ.get("PADESCO_DOWNLOAD_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    return get_default_download_dir()


def _windows_logical_drives():
    if sys.platform != "win32":
        return []
    try:
        import ctypes

        buffer = ctypes.create_unicode_buffer(512)
        length = ctypes.windll.kernel32.GetLogicalDriveStringsW(len(buffer), buffer)
        if not length:
            return []
        raw = buffer.value
        return [d for d in raw.split("\x00") if d]
    except Exception:
        return []


def _windows_drive_type(root):
    if sys.platform != "win32":
        return 0
    try:
        import ctypes

        return ctypes.windll.kernel32.GetDriveTypeW(str(root))
    except Exception:
        return 0


def _windows_volume_label(root):
    if sys.platform != "win32":
        return ""
    try:
        import ctypes

        name_buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            str(root), name_buf, len(name_buf), None, None, None, None, 0
        )
        if ok:
            return name_buf.value.strip()
    except Exception:
        pass
    return ""


def is_writable_dir(target_dir):
    target = Path(target_dir)
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / f".padesco_write_test_{os.getpid()}"
        probe.write_bytes(b"ok")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def list_removable_drives():
    if not is_windows():
        return []
    drives = []
    for root in _windows_logical_drives():
        if _windows_drive_type(root) != DRIVE_REMOVABLE:
            continue
        root_path = Path(root)
        try:
            if not root_path.exists():
                continue
            usage = shutil.disk_usage(root_path)
        except OSError:
            continue
        drive_letter = root.rstrip("\\/")
        label = _windows_volume_label(root) or "Clé USB"
        target_path = root_path / APP_FOLDER_NAME
        drives.append({
            "drive": drive_letter,
            "root": str(root_path),
            "label": label,
            "path": str(target_path),
            "free_bytes": usage.free,
            "total_bytes": usage.total,
            "writable": is_writable_dir(target_path),
        })
    return drives


def is_removable_path(path):
    if not is_windows():
        return False
    drive = Path(path).drive
    if not drive:
        return False
    return _windows_drive_type(drive + "\\") == DRIVE_REMOVABLE


def validate_destination(path):
    if not path or not str(path).strip():
        return {"ok": False, "error": "Chemin de destination manquant."}
    target = Path(str(path).strip()).expanduser()
    if is_windows() and target.drive:
        drive_root = Path(target.drive + "\\")
        if not drive_root.exists():
            return {"ok": False, "error": f"Le lecteur {target.drive} n'est pas connecté ou monté."}
    try:
        target.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(target)
    except OSError:
        return {"ok": False, "error": "Dossier de destination inaccessible ou non monté."}
    if not is_writable_dir(target):
        return {"ok": False, "error": "Dossier de destination protégé en écriture."}
    removable = is_removable_path(target)
    label = _windows_volume_label(target.drive + "\\") if (is_windows() and target.drive) else ""
    return {
        "ok": True,
        "path": str(target),
        "free_bytes": usage.free,
        "removable": removable,
        "label": label or ("Clé USB" if removable else ""),
    }


def is_destination_disconnected_error(error):
    if isinstance(error, (PermissionError, FileNotFoundError)):
        return True
    if isinstance(error, OSError):
        winerror = getattr(error, "winerror", None)
        if winerror in (2, 3, 15, 21, 55, 1117, 1167, 433):
            return True
        if error.errno in (errno.ENOENT, errno.ENODEV, errno.EIO, errno.EROFS, errno.EACCES):
            return True
    return False



def pick_folder(initial_dir=None):
    if is_android():
        raise RuntimeError("La sélection visuelle de dossier n'est pas disponible sur Android/Termux.")
    if is_windows():
        safe_initial = str(initial_dir or "").replace("'", "''")
        script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$chosen = $null; "
            "try { "
            "  $code = @'\n"
            "using System;\n"
            "using System.Runtime.InteropServices;\n"
            "public static class ModernFolderPicker {\n"
            "    [ComImport, Guid(\"DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7\")] class FileOpenDialogRCW {}\n"
            "    [ComImport, Guid(\"42f85136-db7e-439c-85f1-e4075d135fc8\"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]\n"
            "    interface IFileDialog {\n"
            "        [PreserveSig] int Show(IntPtr parent);\n"
            "        void SetFileTypes(uint cFileTypes, IntPtr rgFilterSpec);\n"
            "        void SetFileTypeIndex(uint iFileType);\n"
            "        void GetFileTypeIndex(out uint piFileType);\n"
            "        void Advise(IntPtr pfde, out uint pdwCookie);\n"
            "        void Unadvise(uint dwCookie);\n"
            "        void SetOptions(uint fos);\n"
            "        void GetOptions(out uint pfos);\n"
            "        void SetDefaultFolder(IShellItem psi);\n"
            "        void SetFolder(IShellItem psi);\n"
            "        void GetFolder(out IShellItem ppsi);\n"
            "        void GetCurrentSelection(out IShellItem ppsi);\n"
            "        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);\n"
            "        void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string pszName);\n"
            "        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);\n"
            "        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string pszText);\n"
            "        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string pszLabel);\n"
            "        void GetResult(out IShellItem ppsi);\n"
            "    }\n"
            "    [ComImport, Guid(\"43826d1e-e718-42ee-bc55-a1e261c37bfe\"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]\n"
            "    interface IShellItem {\n"
            "        void BindToHandler(IntPtr pbc, [MarshalAs(UnmanagedType.LPStruct)] Guid bhid, [MarshalAs(UnmanagedType.LPStruct)] Guid riid, out IntPtr ppv);\n"
            "        void GetParent(out IShellItem ppsi);\n"
            "        void GetDisplayName(uint sigdnName, [MarshalAs(UnmanagedType.LPWStr)] out string ppszName);\n"
            "    }\n"
            "    [DllImport(\"shell32.dll\", CharSet = CharSet.Unicode)]\n"
            "    static extern int SHCreateItemFromParsingName(string pszPath, IntPtr pbc, [MarshalAs(UnmanagedType.LPStruct)] Guid riid, out IShellItem ppv);\n"
            "    public static string Pick(string initialDir, string title) {\n"
            "        var dlg = (IFileDialog)new FileOpenDialogRCW();\n"
            "        uint opts; dlg.GetOptions(out opts);\n"
            "        dlg.SetOptions(opts | 0x20u | 0x40u);\n"
            "        if (!string.IsNullOrEmpty(title)) dlg.SetTitle(title);\n"
            "        if (!string.IsNullOrEmpty(initialDir)) {\n"
            "            IShellItem item;\n"
            "            if (SHCreateItemFromParsingName(initialDir, IntPtr.Zero, typeof(IShellItem).GUID, out item) == 0 && item != null)\n"
            "                dlg.SetFolder(item);\n"
            "        }\n"
            "        int hr = dlg.Show(IntPtr.Zero);\n"
            "        if (hr != 0) return null;\n"
            "        IShellItem result; dlg.GetResult(out result);\n"
            "        string path; result.GetDisplayName(0x80058000u, out path);\n"
            "        return path;\n"
            "    }\n"
            "}\n"
            "'@; "
            "  Add-Type -TypeDefinition $code -Language CSharp; "
            f"  $init = '{safe_initial}'; "
            "  if ($init -and -not (Test-Path -LiteralPath $init)) { $init = '' }; "
            "  $chosen = [ModernFolderPicker]::Pick($init, 'Choisis le dossier ou la cle USB de destination'); "
            "} catch { "
            "  Add-Type -AssemblyName System.Windows.Forms; "
            "  $dlg = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "  $dlg.Description = 'Choisis le dossier ou la cle USB de destination'; "
            "  $dlg.ShowNewFolderButton = $true; "
            f"  if ('{safe_initial}' -and (Test-Path -LiteralPath '{safe_initial}')) {{ $dlg.SelectedPath = '{safe_initial}' }}; "
            "  $top = New-Object System.Windows.Forms.Form; $top.TopMost = $true; "
            "  if ($dlg.ShowDialog($top) -eq [System.Windows.Forms.DialogResult]::OK) { $chosen = $dlg.SelectedPath }; "
            "  $top.Dispose(); "
            "}; "
            "if ($chosen) { Write-Output $chosen }"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError("Impossible d'ouvrir la fenêtre de choix de dossier.")
        chosen = proc.stdout.strip()
        return chosen or None
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            chosen = filedialog.askdirectory(
                initialdir=str(initial_dir) if initial_dir else None,
                title="Choisis le dossier de destination",
            )
        finally:
            root.destroy()
        return chosen or None
    except Exception as error:
        raise RuntimeError("Impossible d'ouvrir la fenêtre de choix de dossier.") from error

def open_browser(url=f"http://{DEFAULT_HOST}:{DEFAULT_PORT}"):
    if is_android():
        subprocess.run(["termux-open-url", url], check=False)
        return
    webbrowser.open(url)


def acquire_wake_lock(logger=None):
    if not is_android():
        return False
    try:
        subprocess.run(["termux-wake-lock"], check=False, timeout=5)
        return True
    except Exception:
        if logger:
            logger.warning("termux-wake-lock indisponible")
        return False


def release_wake_lock(logger=None):
    if not is_android():
        return False
    try:
        subprocess.run(["termux-wake-unlock"], check=False, timeout=5)
        return True
    except Exception:
        if logger:
            logger.warning("termux-wake-unlock indisponible")
        return False


def scan_media(path, logger=None):
    if not is_android():
        return False
    try:
        subprocess.run(
            [
                "am",
                "broadcast",
                "-a",
                "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                "-d",
                Path(path).resolve().as_uri(),
            ],
            check=False,
            timeout=10,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        if logger:
            logger.warning("scan média indisponible")
        return False


def find_ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    if is_windows():
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ffmpeg" / "bin" / "ffmpeg.exe",
            Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
        ]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    return None


def is_ffmpeg_available():
    return find_ffmpeg() is not None


def ffmpeg_missing_message():
    if is_windows():
        return (
            "FFmpeg est introuvable. Installe-le avec « winget install Gyan.FFmpeg » "
            "dans PowerShell (puis redémarre le terminal), ou télécharge-le sur "
            "https://ffmpeg.org/download.html et ajoute son dossier bin au PATH."
        )
    if is_android():
        return "FFmpeg est introuvable. Installe-le dans Termux avec : pkg install -y ffmpeg"
    return "FFmpeg est introuvable. Installe FFmpeg et vérifie qu'il est accessible dans le PATH."


def is_local_host(host_header, port=DEFAULT_PORT):
    if not host_header or not isinstance(host_header, str):
        return False
    value = host_header.strip().lower()
    if not value:
        return False

    if value.startswith("["):
        end = value.find("]")
        if end == -1:
            return False
        hostname = value[1:end]
        rest = value[end + 1:]
        host_port = rest[1:] if rest.startswith(":") else (None if not rest else "")
    elif ":" in value:
        hostname, host_port = value.rsplit(":", 1)
    else:
        hostname, host_port = value, None

    if hostname not in ("127.0.0.1", "localhost", "::1"):
        return False
    if host_port is not None and host_port != str(port):
        return False
    return True


def format_saved_path(path, base_dir):
    target = Path(path)
    base = Path(base_dir)
    try:
        return str(target.relative_to(base.parent))
    except ValueError:
        return str(target)


def sanitize_filename_stem(name, default="fichier"):
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name or "")).strip(" .")
    if stem.upper() in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        stem = f"_{stem}"
    stem = stem.encode()[:150].decode(errors="ignore")
    return stem or default


def parse_content_range(header_value):
    if not header_value or not isinstance(header_value, str):
        return None
    match = re.match(r"^\s*bytes\s+(\d+)-(\d+)/(\d+|\*)\s*$", header_value, re.IGNORECASE)
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2))
    total = int(match.group(3)) if match.group(3) != "*" else None
    if end < start:
        return None
    if total is not None and end >= total:
        return None
    return start, end, total


def error_details_hint():
    if is_android():
        return "Détails dans Termux."
    return "Détails dans la console."
