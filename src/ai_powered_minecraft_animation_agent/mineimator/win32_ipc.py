"""Optional Windows desktop IPC helpers for official Mine-imator (recent staging, launch, viewport capture)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from .assets import find_mineimator_dir


def stage_recent_project(
    miproject_path: str | Path,
    mineimator_dir: str | Path | None = None,
    *,
    project_name: str | None = None,
) -> Path:
    """Pin a .miproject to slot 0 in Data/recent.midata so Mine-imator shows it first."""
    root = find_mineimator_dir(mineimator_dir)
    if root is None:
        raise FileNotFoundError("Could not locate Mine-imator installation directory.")

    recent_path = root / "Data" / "recent.midata"
    if recent_path.exists():
        data: dict[str, Any] = json.loads(recent_path.read_text(encoding="utf-8"))
    else:
        data = {"list": []}

    target = Path(miproject_path).resolve()
    normalized = target.as_posix()
    entries = [e for e in data.get("list", []) if e.get("filename") != normalized]
    entries.insert(0, {
        "name": project_name or target.stem,
        "author": "",
        "description": "",
        "thumbnail": 0,
        "filename": normalized,
        "last_opened": 46385.0,
        "pinned": False,
    })
    data["list"] = entries
    recent_path.write_text(json.dumps(data, indent="\t", ensure_ascii=False), encoding="utf-8")
    return recent_path


def launch_mineimator(
    miproject_path: str | Path | None = None,
    mineimator_dir: str | Path | None = None,
) -> int:
    """Launch official Mine-imator.exe (optionally passing a .miproject path). Returns PID."""
    if sys.platform != "win32":
        raise RuntimeError("launch_mineimator is only supported on Windows.")
    root = find_mineimator_dir(mineimator_dir)
    if root is None:
        raise FileNotFoundError("Could not locate Mine-imator installation directory.")
    exe = root / "Mine-imator.exe"
    if not exe.exists():
        raise FileNotFoundError(f"Mine-imator executable not found: {exe}")

    args = [str(exe)]
    if miproject_path is not None:
        args.append(str(Path(miproject_path).resolve()))
    proc = subprocess.Popen(args, cwd=str(root))
    return proc.pid


def find_mineimator_hwnd() -> int | None:
    """Find the top-level window handle (HWND) of a running Mine-imator instance, or None."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if "Mine-imator" in buf.value:
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(_enum_cb, 0)
    return found[0] if found else None


def capture_mineimator_window(output_path: str | Path) -> Path:
    """Capture the running Mine-imator window to a PNG using Win32 PrintWindow."""
    if sys.platform != "win32":
        raise RuntimeError("capture_mineimator_window is only supported on Windows.")
    import ctypes
    from ctypes import wintypes
    from PIL import Image

    hwnd = find_mineimator_hwnd()
    if hwnd is None:
        raise RuntimeError("No visible Mine-imator window found.")

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width <= 0 or height <= 0:
        raise RuntimeError(f"Invalid Mine-imator window dimensions: {width}x{height}")

    hwnd_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
    old_bmp = gdi32.SelectObject(mem_dc, bmp)

    try:
        PW_RENDERFULLCONTENT = 0x00000002
        ok = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)
        if not ok:
            raise RuntimeError("Win32 PrintWindow failed to capture Mine-imator.")

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD),
                ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = width
        bmi.biHeight = -height
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        buf = ctypes.create_string_buffer(width * height * 4)
        gdi32.GetDIBits(mem_dc, bmp, 0, height, buf, ctypes.byref(bmi), 0)
        img = Image.frombuffer("RGBA", (width, height), buf, "raw", "BGRA", 0, 1)
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out, format="PNG")
        return out
    finally:
        gdi32.SelectObject(mem_dc, old_bmp)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)
