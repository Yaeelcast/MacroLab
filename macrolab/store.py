"""Juegos (perfiles), macros, presets y ajustes globales. Sin interfaz, para poder probarlo."""
import json
import shutil
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import profile
from .profile import Profile
from .tools import BUTTONS, SPECIAL, parse_target

RESERVED_KEYS = {"f9", "f10", "f11", "f12"}        # F9 termina grabaciones, F10 overlay, F11 pausa, F12 detiene
SETTINGS_FILE = Path("settings.json")
BAD_CHARS = set('<>:"/\\|?*')


def _num(value, cast, label):
    try:
        return cast(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} no es un número válido") from None


def valid_name(name):
    name = (name or "").strip()
    if not name or len(name) > 60 or name.endswith(".") or any(c in BAD_CHARS for c in name):
        raise ValueError('Nombre no válido: máximo 60 caracteres y sin < > : " / \\ | ? *')
    return name


def validate_hotkey(hk):
    hk = (hk or "").strip().lower()
    if not (len(hk) == 1 or hk in SPECIAL):
        raise ValueError(f"Tecla no válida: '{hk}'")
    if hk in RESERVED_KEYS:
        raise ValueError(f"{hk.upper()} está reservada (F9 grabar, F10 overlay, F11 pausa, F12 detener)")
    return hk


# ---------- juegos ----------
def _path(name):
    return profile.PROFILES_DIR / f"{name}.json"


def list_games():
    d = profile.PROFILES_DIR
    return sorted((p.stem for p in d.glob("*.json")), key=str.lower) if d.exists() else []


def mtime(name):
    try:
        return _path(name).stat().st_mtime_ns
    except OSError:
        return None


def _taken(name):
    return name.lower() in {n.lower() for n in list_games()}


def safe_name(text, default="Juego"):
    """Convierte cualquier texto en un nombre de archivo válido."""
    text = "".join(" " if c in BAD_CHARS else c for c in (text or "")).strip(" .")
    return " ".join(text.split())[:60] or default


def unique_name(base):
    name, i = base, 2
    while _taken(name):
        name, i = f"{base} ({i})", i + 1
    return name


def load_game(name):
    if not _path(name).exists():
        raise ValueError(f"No existe el juego '{name}'")
    return Profile.load(name)


def find_game(ident, exe_name=""):
    """Perfil que corresponde al juego detectado (por AppID, luego por .exe, luego por nombre) o None."""
    known = []
    for g in list_games():
        try:
            known.append((g, Profile.load(g).info or {}))
        except (ValueError, TypeError, OSError):
            continue
    appid, exe, name = ident.get("steam_appid"), (exe_name or "").lower(), (ident.get("name") or "").lower()
    for g, info in known:
        if appid and info.get("steam_appid") == appid:
            return g
    for g, info in known:
        if exe and (info.get("exe") or "").lower() == exe:
            return g
    for g, info in known:
        if name and (g.lower() == name or (info.get("name") or "").lower() == name):
            return g
    return None


def create_game(name, window_title=""):
    name = valid_name(name)
    if _taken(name):
        raise ValueError(f"Ya existe un juego llamado '{name}'")
    p = Profile(name=name, window_title=(window_title or "").strip())
    p.save()
    return p


def delete_game(name):
    _path(name).unlink(missing_ok=True)


def rename_game(old, new):
    new = valid_name(new)
    if new.lower() != old.lower() and _taken(new):
        raise ValueError(f"Ya existe un juego llamado '{new}'")
    p = load_game(old)
    p.name = new
    if new.lower() == old.lower():               # solo cambian mayúsculas: en Windows es el mismo archivo
        _path(old).unlink(missing_ok=True)
        p.save()
    else:
        p.save()
        _path(old).unlink(missing_ok=True)
    return p


def duplicate_game(old, new):
    new = valid_name(new)
    if _taken(new):
        raise ValueError(f"Ya existe un juego llamado '{new}'")
    p = load_game(old)
    p.name = new
    p.save()
    return p


def export_game(name, dest):
    shutil.copyfile(_path(name), dest)


def import_game(src):
    try:
        p = Profile(**json.loads(Path(src).read_text(encoding="utf-8")))
        p.name = unique_name(valid_name(p.name))
    except (OSError, ValueError, TypeError, AttributeError) as e:
        raise ValueError(f"Archivo no válido: {e}") from None
    p.save()
    return p


# ---------- macros ----------
def rename_key(d, old, new):
    """Renombra una clave conservando el orden."""
    if new in d and new != old:
        raise ValueError(f"Ya existe '{new}'")
    items = [(new if k == old else k, v) for k, v in d.items()]
    d.clear()
    d.update(items)


def rename_macro(p, old, new):
    new = (new or "").strip()
    if not new:
        raise ValueError("El nombre no puede estar vacío")
    rename_key(p.macros, old, new)
    if old in p.origins:
        rename_key(p.origins, old, new)


def delete_macro(p, name):
    p.macros.pop(name, None)
    p.origins.pop(name, None)


# ---------- presets ----------
def make_click(button="left", cps=10, count=None, at=None, hotkey="f8"):
    if button not in BUTTONS:
        raise ValueError("El botón debe ser left, right o middle")
    cps = _num(cps, float, "Los clics por segundo")
    if not 0.1 <= cps <= 100:
        raise ValueError("Los clics por segundo deben estar entre 0.1 y 100")
    count = _num(count, int, "El límite de clics") if str(count or "").strip() else None
    if count is not None and count < 1:
        raise ValueError("El límite de clics debe ser 1 o más")
    at = [_num(at[0], int, "X"), _num(at[1], int, "Y")] if at else None
    return {"type": "click", "button": button, "cps": cps, "count": count, "at": at,
            "hotkey": validate_hotkey(hotkey), "now": False}


def make_hold(targets, hotkey="f8"):
    if isinstance(targets, str):
        targets = targets.replace(",", " ").split()
    if not targets:
        raise ValueError("Escribe al menos una tecla o botón")
    for t in targets:
        parse_target(t)
    return {"type": "hold", "targets": [t.lower() for t in targets], "hotkey": validate_hotkey(hotkey), "now": False}


# ---------- ajustes globales ----------
@dataclass
class Settings:
    countdown: int = 3                 # segundos antes de ejecutar algo desde la ventana
    toggle_hotkey: str = "f8"          # tecla de encendido por defecto para presets nuevos
    overlay_alpha: float = 0.9         # opacidad del overlay
    admin_on_start: bool = False       # abrir MacroLab siempre como administrador
    admin_overlay: bool = False        # abrir el overlay como administrador
    auto_detect: bool = True           # detectar el juego en primer plano
    auto_create: bool = True           # crear el perfil solo para juegos de Steam/Epic/GOG/Riot/EA/Ubisoft
    online_lookup: bool = True         # buscar información en internet (Steam, PCGamingWiki, foros)
    scan_modules: bool = False         # leer los módulos del juego para ver DirectX/Vulkan (opcional)
    forum_feeds: list = field(default_factory=list)    # foros propios: URL https con {query}
    last_game: str = ""

    def validate(self):
        self.countdown = _num(self.countdown, int, "La cuenta atrás")
        if not 0 <= self.countdown <= 10:
            raise ValueError("La cuenta atrás va de 0 a 10 segundos")
        self.overlay_alpha = _num(self.overlay_alpha, float, "La opacidad")
        if not 0.3 <= self.overlay_alpha <= 1:
            raise ValueError("La opacidad va de 0.3 a 1.0")
        self.toggle_hotkey = validate_hotkey(self.toggle_hotkey)
        self.admin_on_start, self.admin_overlay = bool(self.admin_on_start), bool(self.admin_overlay)
        self.auto_detect, self.auto_create = bool(self.auto_detect), bool(self.auto_create)
        self.online_lookup, self.scan_modules = bool(self.online_lookup), bool(self.scan_modules)
        feeds = [str(f).strip() for f in (self.forum_feeds or []) if str(f).strip()]
        if len(feeds) > 5:
            raise ValueError("Máximo 5 foros personalizados")
        for f in feeds:
            if not f.lower().startswith("https://") or "{query}" not in f:
                raise ValueError(f"Cada foro debe ser una URL https que incluya {{query}}: {f}")
        self.forum_feeds = feeds
        return self

    @classmethod
    def load(cls):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            known = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in data.items() if k in known}).validate()
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def save(self):
        SETTINGS_FILE.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
