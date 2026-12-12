"""Detecta el juego en primer plano y cómo se está ejecutando (resolución, modo de ventana, Hz...).

Usa solo llamadas normales de ventanas de Windows, las mismas que cualquier overlay. La lectura de los
módulos del proceso (para saber la API gráfica) es opcional y viene APAGADA: algunos antitrampas
vigilan que otros programas abran los procesos de los juegos.
"""
import os
import re
from pathlib import Path

IGNORED_EXES = {
    "explorer.exe", "searchhost.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
    "applicationframehost.exe", "textinputhost.exe", "lockapp.exe", "dwm.exe", "taskmgr.exe",
    "cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe", "python.exe",
    "pythonw.exe", "py.exe", "code.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
    "opera.exe", "vivaldi.exe", "discord.exe", "spotify.exe", "steam.exe", "steamwebhelper.exe",
    "epicgameslauncher.exe", "galaxyclient.exe", "battle.net.exe", "notepad.exe", "notepad++.exe",
    "mspaint.exe", "calc.exe", "snippingtool.exe", "obs64.exe", "obs32.exe", "slack.exe", "teams.exe",
    "ms-teams.exe", "outlook.exe", "winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe",
    "vlc.exe", "wmplayer.exe", "zoom.exe", "telegram.exe", "whatsapp.exe",
}
_LIBRARIES = [(("epic games",), "Epic Games"), (("gog games",), "GOG"), (("gog galaxy", "games"), "GOG"),
              (("riot games",), "Riot"), (("ea games",), "EA"), (("ubisoft game launcher", "games"), "Ubisoft")]
_KV = re.compile(r'"(\w+)"\s+"([^"]*)"')
_API_DLLS = {"d3d9.dll": "DirectX 9", "d3d10.dll": "DirectX 10", "d3d11.dll": "DirectX 11", "d3d12.dll": "DirectX 12",
             "vulkan-1.dll": "Vulkan", "opengl32.dll": "OpenGL", "nvngx_dlss.dll": "DLSS"}
WS_CAPTION = 0x00C00000


# ---------- lógica pura (se prueba en cualquier sistema) ----------
def clean_name(raw):
    s = re.sub(r"\.exe$", "", raw or "", flags=re.I)
    s = re.sub(r"[-_ ](win|x)?(32|64)(-shipping)?$", "", s, flags=re.I)
    s = re.sub(r"[-_ ]shipping$", "", s, flags=re.I)
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s.replace("_", " "))
    return re.sub(r"\s+", " ", s).strip()


def classify_mode(win, mon, style):
    """win y mon son (izq, arriba, der, abajo). Pantalla completa exclusiva y sin bordes no se distinguen desde fuera."""
    covers = win[0] <= mon[0] and win[1] <= mon[1] and win[2] >= mon[2] and win[3] >= mon[3]
    has_border = bool(style & WS_CAPTION)
    if covers and not has_border:
        return "Pantalla completa / sin bordes"
    if covers:
        return "Ventana maximizada"
    if not has_border:
        return "Sin bordes (no ocupa toda la pantalla)"
    return "En ventana"


def steam_game_from_path(exe_path):
    """Si el .exe está en una biblioteca de Steam, lee el appmanifest y devuelve {appid, name}."""
    parts = Path(exe_path or "").parts
    low = [p.lower() for p in parts]
    for i in range(len(low) - 2):
        if low[i] == "steamapps" and low[i + 1] == "common":
            install, steamapps = parts[i + 2], Path(*parts[:i + 1])
            break
    else:
        return None
    try:
        manifests = list(steamapps.glob("appmanifest_*.acf"))
    except OSError:
        return None
    for acf in manifests:
        try:
            kv = {}
            for k, v in _KV.findall(acf.read_text(encoding="utf-8", errors="ignore")):
                kv.setdefault(k, v)
            if kv.get("installdir", "").lower() == install.lower() and kv.get("appid", "").isdigit():
                return {"appid": int(kv["appid"]), "name": kv.get("name") or install}
        except OSError:
            continue
    return None


def library_folder(exe_path):
    """Epic, GOG, Riot, EA, Ubisoft: (launcher, carpeta del juego) o (None, None)."""
    parts = Path(exe_path or "").parts
    low = [p.lower() for p in parts]
    for marker, launcher in _LIBRARIES:
        n = len(marker)
        for i in range(len(low) - n):
            if tuple(low[i:i + n]) == marker and i + n < len(parts) - 1:     # la carpeta no puede ser el propio .exe
                return launcher, parts[i + n]
    return None, None


def identify_local(snap):
    """Quién es el juego, sin internet. None si parece una aplicación normal (navegador, explorador...)."""
    exe = (snap.get("exe_name") or "").lower()
    if not exe or exe in IGNORED_EXES:
        return None
    path = snap.get("exe_path") or ""
    steam = steam_game_from_path(path)
    if steam:
        return {"name": steam["name"], "steam_appid": steam["appid"], "confident": True, "launcher": "Steam"}
    launcher, folder = library_folder(path)
    if launcher:
        return {"name": clean_name(folder), "steam_appid": None, "confident": True, "launcher": launcher}
    return {"name": clean_name(snap["exe_name"]) or snap.get("title") or exe, "steam_appid": None, "confident": False, "launcher": None}


def api_names(module_names):
    found = [label for dll, label in _API_DLLS.items() if dll in module_names]
    return sorted(found, key=lambda s: (s == "DLSS", s))


def describe_run(run):
    parts = []
    if run.get("resolution"):
        parts.append("%d×%d" % tuple(run["resolution"]))
    if run.get("mode"):
        parts.append(run["mode"])
    if run.get("refresh_hz"):
        parts.append(f"{run['refresh_hz']} Hz")
    if run.get("dpi_scale"):
        parts.append(f"escala {run['dpi_scale']} %")
    if run.get("apis"):
        parts.append(" + ".join(run["apis"]))
    return " · ".join(parts) or "sin datos"


def quality_notes(run, features=None):
    """Consejos a partir de cómo corre el juego y, si la hay, de la ficha de PCGamingWiki."""
    f, notes = features or {}, []
    res, hz, scale = run.get("resolution") or [], run.get("refresh_hz"), run.get("dpi_scale")
    if run.get("mode") == "En ventana":
        notes.append("Está en ventana: en pantalla completa o sin bordes suele rendir mejor y con menos latencia.")
    if scale and scale != 100:
        notes.append(f"Windows usa escala {scale} %: si el juego se ve borroso o los clics salen corridos, "
                     "revisa la compatibilidad de DPI del ejecutable.")
    if hz and hz > 60 and f.get("120_fps") == "false":
        notes.append(f"Tu monitor va a {hz} Hz, pero según PCGamingWiki el juego podría limitar los FPS por debajo de 120.")
    if len(res) == 2 and res[0] >= 3840 and f.get("4k_ultra_hd") == "false":
        notes.append("Estás en 4K y PCGamingWiki indica que el juego no lo soporta bien.")
    if len(res) == 2 and res[1] and res[0] / res[1] >= 2.2 and f.get("ultrawidescreen") in ("false", "limited", "hackable"):
        notes.append("Pantalla ultra-ancha: PCGamingWiki indica soporte limitado o nulo (puede haber barras o imagen recortada).")
    return notes


# ---------- Windows (ctypes) ----------
_API = {}


def _api():
    """Carga las DLL una sola vez y declara los tipos (sin esto, con 64 bits los manejadores pueden dar error)."""
    if _API:
        return _API
    import ctypes
    from ctypes import wintypes as wt
    u, k, g, p = (ctypes.WinDLL(n) for n in ("user32", "kernel32", "gdi32", "psapi"))   # copias privadas
    ptr, i32 = ctypes.c_void_p, ctypes.c_int
    u.GetForegroundWindow.restype = wt.HWND
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.GetWindowTextLengthW.argtypes = [wt.HWND]
    u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, i32]
    u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    u.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    u.GetWindowLongW.argtypes = [wt.HWND, i32]
    u.GetWindowLongW.restype = ctypes.c_long
    u.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
    u.MonitorFromWindow.restype = ptr
    u.GetMonitorInfoW.argtypes = [ptr, ptr]
    u.GetDpiForWindow.argtypes = [wt.HWND]
    u.GetDpiForWindow.restype = wt.UINT
    g.CreateDCW.argtypes = [wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ptr]
    g.CreateDCW.restype = ptr
    g.GetDeviceCaps.argtypes = [ptr, i32]
    g.GetDeviceCaps.restype = i32
    g.DeleteDC.argtypes = [ptr]
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.OpenProcess.restype = ptr
    k.QueryFullProcessImageNameW.argtypes = [ptr, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    k.QueryFullProcessImageNameW.restype = wt.BOOL
    k.CloseHandle.argtypes = [ptr]
    p.EnumProcessModulesEx.argtypes = [ptr, ctypes.POINTER(ptr), wt.DWORD, ctypes.POINTER(wt.DWORD), wt.DWORD]
    p.EnumProcessModulesEx.restype = wt.BOOL
    p.GetModuleBaseNameW.argtypes = [ptr, ptr, wt.LPWSTR, wt.DWORD]
    p.GetModuleBaseNameW.restype = wt.DWORD

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                    ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32)]
    _API.update(ctypes=ctypes, wt=wt, u=u, k=k, g=g, p=p, MI=MONITORINFOEXW)
    return _API


def _exe_path(pid):
    a = _api()
    ct, wt, k = a["ctypes"], a["wt"], a["k"]
    h = k.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf, size = ct.create_unicode_buffer(1024), wt.DWORD(1024)
        return buf.value if k.QueryFullProcessImageNameW(h, 0, buf, ct.byref(size)) else ""
    finally:
        k.CloseHandle(h)


def _graphics_apis(pid):
    """OPCIONAL (apagado por defecto): lista los módulos del proceso para ver DirectX / Vulkan / OpenGL."""
    a = _api()
    ct, wt, k, p = a["ctypes"], a["wt"], a["k"], a["p"]
    h = k.OpenProcess(0x0410, False, pid)              # QUERY_INFORMATION | VM_READ
    if not h:
        return []
    try:
        mods, need = (ct.c_void_p * 2048)(), wt.DWORD()
        if not p.EnumProcessModulesEx(h, mods, ct.sizeof(mods), ct.byref(need), 0x03):
            return []
        buf, names = ct.create_unicode_buffer(260), set()
        for m in list(mods)[:min(need.value // ct.sizeof(ct.c_void_p), 2048)]:
            if p.GetModuleBaseNameW(h, m, buf, 260):
                names.add(buf.value.lower())
        return api_names(names)
    finally:
        k.CloseHandle(h)


def foreground_snapshot(scan_modules=False):
    """Datos de la ventana en primer plano, o None (otro sistema, ventana propia, minimizada...)."""
    if os.name != "nt":
        return None
    a = _api()
    ct, wt, u, g = a["ctypes"], a["wt"], a["u"], a["g"]
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    if pid.value in (0, os.getpid()):
        return None
    n = u.GetWindowTextLengthW(hwnd)
    buf = ct.create_unicode_buffer(n + 1)
    u.GetWindowTextW(hwnd, buf, n + 1)
    rect, crect = wt.RECT(), wt.RECT()
    u.GetWindowRect(hwnd, ct.byref(rect))
    u.GetClientRect(hwnd, ct.byref(crect))
    cw, ch = crect.right - crect.left, crect.bottom - crect.top
    if cw <= 0 or ch <= 0:
        return None
    mi = a["MI"]()
    mi.cbSize = ct.sizeof(mi)
    u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ct.byref(mi))
    mon = (mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom)
    hz, mon_w, mon_h = None, mon[2] - mon[0], mon[3] - mon[1]
    dc = g.CreateDCW("DISPLAY", mi.szDevice, None, None)
    if dc:
        try:
            v = g.GetDeviceCaps(dc, 116)               # VREFRESH (0 o 1 = «el valor por defecto», no sirve)
            hz = v if v > 1 else None
            mon_w, mon_h = g.GetDeviceCaps(dc, 118) or mon_w, g.GetDeviceCaps(dc, 117) or mon_h
        finally:
            g.DeleteDC(dc)
    try:
        scale = round(u.GetDpiForWindow(hwnd) * 100 / 96)
    except (AttributeError, OSError):
        scale = None
    path = _exe_path(pid.value)
    style = u.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF   # GWL_STYLE
    win = (rect.left, rect.top, rect.right, rect.bottom)
    return {"pid": pid.value, "exe_path": path, "exe_name": os.path.basename(path), "title": buf.value,
            "resolution": (cw, ch), "window": win, "monitor_resolution": (mon_w, mon_h), "refresh_hz": hz,
            "dpi_scale": scale, "mode": classify_mode(win, mon, style),
            "apis": _graphics_apis(pid.value) if scan_modules else []}


def run_summary(snap):
    """Lo que se guarda en el perfil sobre cómo corrió el juego."""
    return {"resolution": list(snap["resolution"]), "mode": snap["mode"], "refresh_hz": snap["refresh_hz"],
            "dpi_scale": snap["dpi_scale"], "apis": list(snap.get("apis") or [])}
