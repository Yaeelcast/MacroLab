"""MacroLab: macros para juegos. Uso personal.

Programa completo con ventana y menú (juegos, macros, presets, ajustes). Es lo que se abre sin argumentos:
  python main.py            (o doble clic en MacroLab.bat)

También por terminal:

Autoclick y mantener pulsado (arrancan apagadas; F8 enciende/apaga, F12 sale):
  python main.py click --button left --cps 15 [--count 100] [--at X Y] [--now]
  python main.py hold w shift mouse_left [--hotkey f8] [--now]
  ...añade  -p <perfil> --save <nombre>  para guardarlas, y luego:
  python main.py preset <perfil> <nombre>

Elegir un píxel de la pantalla (imprime sus coordenadas):
  python main.py pick

Probar la detección del juego (cambia a su ventana; se analiza a los 5 s):
  python main.py detect

Overlay sobre el juego (pide permisos de administrador solo; F10 clic-a-través, F12 salir):
  python main.py overlay [perfil] [--no-admin]
  En el overlay, el botón «Punto» de cada autoclick y de cada macro te deja elegir en qué píxel actúa.

Cualquier comando acepta --admin para correr como administrador. Hazlo si el juego corre como
admin: Windows ignora las teclas de un programa con menos privilegios.

Macros grabadas y reglas por pantalla:
  python main.py record <perfil> <macro>         graba teclado/ratón (F9 termina)
  python main.py play   <perfil> <macro> [--speed 1.0] [--origin X Y]
  python main.py snap   <perfil> [region]        guarda un recorte para calibrar
  python main.py run    <perfil> [--dry-run]     ejecuta las reglas (F12 para, F11 pausa)
  python main.py list   <perfil>                 muestra macros, presets y reglas
"""
import argparse
import os
import sys
import time
from threading import Event

from macrolab.admin import ensure_admin, is_admin
from macrolab.picker import dpi_aware
from macrolab.profile import Profile


def panic(stop: Event, engine=None):
    from pynput import keyboard
    keys = {"<f12>": stop.set}
    if engine:
        keys["<f11>"] = lambda: setattr(engine, "paused", not engine.paused)
    h = keyboard.GlobalHotKeys(keys)
    h.start()
    return h


def countdown(n=3):
    for i in range(n, 0, -1):
        print(f"  empezando en {i}...")
        time.sleep(1)


def common(sp):
    sp.add_argument("--hotkey", default="f8", help="tecla para encender/apagar (default f8)")
    sp.add_argument("--now", action="store_true", help="encender tras 3 s sin esperar la tecla")
    sp.add_argument("-p", "--perfil", help="perfil donde guardar")
    sp.add_argument("--save", metavar="NOMBRE", help="guardar como preset en el perfil")


def main():
    if "--admin" in sys.argv:
        sys.argv.remove("--admin")
        ensure_admin()
    if len(sys.argv) == 1:
        sys.argv.append("app")             # sin argumentos: abre la ventana principal
    dpi_aware()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("click")
    c.add_argument("--button", choices=["left", "right", "middle"], default="left")
    c.add_argument("--cps", type=float, default=10, help="clics por segundo (0.1 a 100)")
    c.add_argument("--count", type=int, help="parar tras N clics")
    c.add_argument("--at", type=int, nargs=2, metavar=("X", "Y"), help="clic en una posición fija")
    common(c)
    h = sub.add_parser("hold")
    h.add_argument("targets", nargs="+", help="teclas o mouse_left/mouse_right/mouse_middle")
    common(h)
    sub.add_parser("app")
    sub.add_parser("pick")
    sub.add_parser("detect")
    ov = sub.add_parser("overlay"); ov.add_argument("perfil", nargs="?"); ov.add_argument("--no-admin", action="store_true")
    pr = sub.add_parser("preset"); pr.add_argument("perfil"); pr.add_argument("nombre")

    s = sub.add_parser("snap"); s.add_argument("perfil"); s.add_argument("region", nargs="?")
    r = sub.add_parser("record"); r.add_argument("perfil"); r.add_argument("macro")
    p = sub.add_parser("play"); p.add_argument("perfil"); p.add_argument("macro"); p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--origin", type=int, nargs=2, metavar=("X", "Y"), help="primer clic de la macro en este píxel")
    u = sub.add_parser("run"); u.add_argument("perfil"); u.add_argument("--dry-run", action="store_true"); u.add_argument("--fps", type=int, default=10)
    l = sub.add_parser("list"); l.add_argument("perfil")
    a = ap.parse_args()

    if a.cmd in ("click", "hold"):
        from macrolab import tools
        if a.cmd == "click":
            if not 0.1 <= a.cps <= 100:
                ap.error("--cps debe estar entre 0.1 y 100")
            cfg = {"type": "click", "button": a.button, "cps": a.cps, "count": a.count,
                   "at": a.at, "hotkey": a.hotkey.lower(), "now": a.now}
        else:
            try:
                [tools.parse_target(t) for t in a.targets]
            except ValueError as e:
                ap.error(str(e))
            cfg = {"type": "hold", "targets": [t.lower() for t in a.targets],
                   "hotkey": a.hotkey.lower(), "now": a.now}
        if a.save:
            if not a.perfil:
                ap.error("--save necesita -p/--perfil")
            prof = Profile.load(a.perfil)
            prof.presets[a.save] = cfg
            print(f"Preset '{a.save}' guardado en", prof.save())
        tools.launch(cfg)
        return

    if a.cmd == "app":
        os.chdir(os.path.dirname(os.path.abspath(__file__)))    # los datos viven junto al programa
        from macrolab.store import Settings
        if Settings.load().admin_on_start:
            ensure_admin()
        from macrolab.gui import run_app
        run_app()
        return

    if a.cmd == "detect":
        from macrolab import detect
        from macrolab.store import Settings
        print("Cambia a la ventana del juego: se analiza en 5 segundos...")
        time.sleep(5)
        snap = detect.foreground_snapshot(Settings.load().scan_modules)
        if not snap:
            print("No pude leer la ventana en primer plano (la detección solo funciona en Windows).")
            return
        ident, run = detect.identify_local(snap), detect.run_summary(snap)
        print("Proceso:", snap["exe_path"] or "(no se pudo leer: ¿el juego corre como administrador?)")
        print("Título: ", snap["title"])
        print("Juego:  ", f"{ident['name']} ({ident['launcher'] or 'sin biblioteca conocida'})" if ident else "no parece un juego")
        print("Corre:  ", detect.describe_run(run))
        for note in detect.quality_notes(run):
            print("  •", note)
        return

    if a.cmd == "pick":
        import tkinter as tk
        from macrolab.picker import pick_point
        root = tk.Tk(); root.withdraw()
        res = pick_point(root); root.destroy()
        print("Cancelado." if not res else "Sin punto." if res[0] == "clear" else f"Punto: {res[1][0]} {res[1][1]}")
        return

    if a.cmd == "overlay":
        from macrolab.overlay import run_overlay
        admin = is_admin() if a.no_admin else ensure_admin()
        run_overlay(Profile.load(a.perfil) if a.perfil else Profile("overlay"), admin)
        return

    prof = Profile.load(a.perfil)

    if a.cmd == "preset":
        from macrolab import tools
        if a.nombre not in prof.presets:
            ap.error(f"No existe '{a.nombre}'. Presets: {', '.join(prof.presets) or '(ninguno)'}")
        tools.launch(prof.presets[a.nombre])

    elif a.cmd == "list":
        print("Macros: ", ", ".join(prof.macros) or "(ninguna)")
        print("Presets:", ", ".join(f"{k} [{tools_desc(v)}]" for k, v in prof.presets.items()) or "(ninguno)")
        print("Reglas: ", ", ".join(r["name"] for r in prof.rules) or "(ninguna)")

    elif a.cmd == "snap":
        from PIL import Image
        from macrolab.vision import Screen
        region = prof.regions.get(a.region) if a.region else None
        out = f"snap_{a.region or 'completo'}.png"
        Image.fromarray(Screen(prof.window_title).grab(region)).save(out)
        print("Guardado:", out)

    elif a.cmd == "record":
        from macrolab.inputs import record
        print("Grabando... pulsa F9 para terminar.")
        prof.macros[a.macro] = record()
        print(f"Macro '{a.macro}' guardada con {len(prof.macros[a.macro])} eventos en", prof.save())

    elif a.cmd == "play":
        from macrolab.inputs import play
        stop = Event(); panic(stop)
        countdown()
        play(prof.macros[a.macro], a.speed, stop, a.origin)

    elif a.cmd == "run":
        from macrolab.engine import Engine
        from macrolab.inputs import Actuator
        from macrolab.vision import Screen
        stop = Event()
        engine = Engine(prof, Screen(prof.window_title).grab, Actuator(prof, stop, a.dry_run), fps=a.fps)
        engine.stop = stop
        panic(stop, engine)
        print(f"Perfil '{prof.name}' con {len(prof.rules)} reglas. F12 = parar, F11 = pausa.")
        countdown()
        engine.run()


def tools_desc(cfg):
    from macrolab.tools import describe
    return describe(cfg)


def _pausa_si_admin():
    # una ventana elevada se cierra sola al terminar: sin esto no verías el error
    if os.name == "nt" and is_admin():
        input("\nPulsa Enter para cerrar...")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (0, None):
            _pausa_si_admin()
        raise
    except ModuleNotFoundError as e:
        if e.name in ("numpy", "mss", "PIL", "cv2", "pygetwindow", "pytesseract"):
            print(f"Falta '{e.name}'. Esa función es opcional: pip install -r requirements-vision.txt")
        else:
            import traceback
            traceback.print_exc()
        _pausa_si_admin()
    except Exception:
        import traceback
        traceback.print_exc()
        _pausa_si_admin()
