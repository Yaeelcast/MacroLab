"""Perfil = todo lo que el programa sabe de UN juego (regiones, reglas y macros)."""
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

PROFILES_DIR = Path("profiles")


@dataclass
class Profile:
    name: str
    window_title: str = ""                         # parte del título de la ventana; vacío = pantalla completa
    regions: dict = field(default_factory=dict)    # nombre -> [x, y, w, h] relativo a la ventana
    rules: list = field(default_factory=list)      # reglas "si pasa X, haz Y"
    macros: dict = field(default_factory=dict)     # nombre -> lista de eventos grabados
    presets: dict = field(default_factory=dict)    # nombre -> config de autoclick / mantener pulsado
    notes: str = ""                                 # notas libres sobre el juego
    info: dict = field(default_factory=dict)       # ficha del juego: Steam, PCGamingWiki, hilos, última ejecución
    links: list = field(default_factory=list)      # enlaces de foros que tú fijaste (permanentes)
    origins: dict = field(default_factory=dict)    # macro -> [x, y] donde cae su primer clic

    @classmethod
    def load(cls, name: str) -> "Profile":
        path = PROFILES_DIR / f"{name}.json"
        if not path.exists():
            return cls(name=name)
        return cls(**json.loads(path.read_text(encoding="utf-8")))

    def save(self) -> Path:
        PROFILES_DIR.mkdir(exist_ok=True)
        path = PROFILES_DIR / f"{self.name}.json"
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        return path
