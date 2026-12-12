"""Ventana principal de MacroLab: juegos, macros, presets y ajustes en un solo programa."""
import copy
import json
import os
import queue
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from threading import Event, Thread
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import detect, knowledge, sources, store, tools
from .admin import ensure_admin, is_admin
from .picker import pick_point
from .store import Settings

APP = "MacroLab"
MAIN = Path(__file__).resolve().parent.parent / "main.py"
KEYS_HELP = ("Tecla de encendido (F8 por defecto, configurable): enciende/apaga un autoclick o «mantener pulsado»\n"
             "F9: termina una grabación de macro\nF10: en el overlay, alterna clic-a-través\n"
             "F11: pausa las reglas por pantalla\nF12: detiene lo que esté en marcha\n\n"
             "Ctrl+N nuevo juego · Ctrl+R grabar macro · Ctrl+S guardar")


class PresetDialog:
    """Crea o edita un autoclick / «mantener pulsado». Deja el resultado en self.result = (nombre, cfg) o None."""

    def __init__(self, parent, settings, name, cfg, kind, pick, taken):
        cfg = cfg or {}
        self.result, self.pick, self.taken, self.old = None, pick, taken, name
        self.kind = cfg.get("type", kind)
        at = cfg.get("at") or ["", ""]
        self.v = {k: tk.StringVar(value=str(val)) for k, val in {
            "name": name or "", "button": cfg.get("button", "left"), "cps": cfg.get("cps", 10),
            "count": cfg.get("count") or "", "x": at[0], "y": at[1],
            "hotkey": cfg.get("hotkey", settings.toggle_hotkey), "targets": " ".join(cfg.get("targets", [])),
        }.items()}
        t = self.top = tk.Toplevel(parent)
        t.title("Autoclick" if self.kind == "click" else "Mantener pulsado")
        t.resizable(False, False)
        f = ttk.Frame(t, padding=12)
        f.pack()

        def row(i, text, widget):
            ttk.Label(f, text=text).grid(row=i, column=0, sticky="w", pady=3)
            widget.grid(row=i, column=1, sticky="we", padx=(8, 0), pady=3)

        row(0, "Nombre", ttk.Entry(f, textvariable=self.v["name"], width=30))
        if self.kind == "click":
            row(1, "Botón", ttk.Combobox(f, textvariable=self.v["button"], values=sorted(tools.BUTTONS), state="readonly", width=10))
            row(2, "Clics por segundo", ttk.Spinbox(f, from_=0.1, to=100, increment=1, textvariable=self.v["cps"], width=8))
            row(3, "Parar tras N clics (opcional)", ttk.Entry(f, textvariable=self.v["count"], width=8))
            pt = ttk.Frame(f)
            ttk.Entry(pt, textvariable=self.v["x"], width=6).pack(side="left")
            ttk.Entry(pt, textvariable=self.v["y"], width=6).pack(side="left", padx=4)
            ttk.Button(pt, text="Elegir en pantalla", command=self._pick).pack(side="left")
            row(4, "Punto X, Y (vacío = cursor)", pt)
        else:
            row(1, "Teclas / botones", ttk.Entry(f, textvariable=self.v["targets"], width=30))
            ttk.Label(f, text="Ej.: w shift  ·  mouse_left  ·  space", foreground="gray").grid(row=2, column=1, sticky="w", padx=(8, 0))
        row(5, "Tecla de encendido", ttk.Entry(f, textvariable=self.v["hotkey"], width=8))
        b = ttk.Frame(f)
        b.grid(row=6, column=0, columnspan=2, pady=(10, 0), sticky="e")
        ttk.Button(b, text="Aceptar", command=self._ok).pack(side="left")
        ttk.Button(b, text="Cancelar", command=t.destroy).pack(side="left", padx=(6, 0))
        t.bind("<Escape>", lambda e: t.destroy())
        t.bind("<Return>", lambda e: self._ok())
        t.transient(parent)
        t.grab_set()
        parent.wait_window(t)

    def _pick(self):
        try:
            cur = (int(self.v["x"].get()), int(self.v["y"].get()))
        except ValueError:
            cur = None
        self.top.grab_release()                 # con el grab activo, el selector no recibiría clics
        self.top.withdraw()
        res = self.pick(cur)
        self.top.deiconify()
        self.top.grab_set()
        if res:
            x, y = res[1] or ("", "")
            self.v["x"].set(x)
            self.v["y"].set(y)

    def _ok(self):
        try:
            name = self.v["name"].get().strip()
            if not name:
                raise ValueError("Ponle un nombre")
            if name != self.old and name in self.taken:
                raise ValueError(f"Ya existe '{name}'")
            hk = self.v["hotkey"].get()
            if self.kind == "click":
                x, y = self.v["x"].get().strip(), self.v["y"].get().strip()
                if bool(x) != bool(y):
                    raise ValueError("Escribe X e Y, o deja ambos vacíos")
                cfg = store.make_click(self.v["button"].get(), self.v["cps"].get(), self.v["count"].get(), (x, y) if x else None, hk)
            else:
                cfg = store.make_hold(self.v["targets"].get(), hk)
        except ValueError as e:
            messagebox.showerror(APP, str(e), parent=self.top)
            return
        self.result = (name, cfg)
        self.top.destroy()


class LinkDialog:
    """Guarda un hilo o página de cualquier foro. self.result = (tipo, título, url, nota) o None."""

    def __init__(self, parent):
        self.result = None
        self.rev = {v: k for k, v in knowledge.KIND_LABELS.items()}
        t = self.top = tk.Toplevel(parent)
        t.title("Agregar enlace de foro")
        t.resizable(False, False)
        f = ttk.Frame(t, padding=12)
        f.pack()
        self.v = {k: tk.StringVar(value=val) for k, val in
                  {"url": "", "title": "", "kind": knowledge.KIND_LABELS["config"], "note": ""}.items()}
        for i, (label, w) in enumerate([
                ("URL (https://…)", ttk.Entry(f, textvariable=self.v["url"], width=60)),
                ("Título", ttk.Entry(f, textvariable=self.v["title"], width=60)),
                ("Tipo", ttk.Combobox(f, textvariable=self.v["kind"], values=list(knowledge.KIND_LABELS.values()), state="readonly", width=14)),
                ("Nota (opcional)", ttk.Entry(f, textvariable=self.v["note"], width=60))]):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=3)
            w.grid(row=i, column=1, sticky="we", padx=(8, 0), pady=3)
        b = ttk.Frame(f)
        b.grid(row=4, column=0, columnspan=2, pady=(10, 0), sticky="e")
        ttk.Button(b, text="Guardar", command=self._ok).pack(side="left")
        ttk.Button(b, text="Cancelar", command=t.destroy).pack(side="left", padx=(6, 0))
        t.bind("<Escape>", lambda e: t.destroy())
        t.transient(parent)
        t.grab_set()
        parent.wait_window(t)

    def _ok(self):
        url = sources.safe_url(self.v["url"].get())
        if not url:
            return messagebox.showerror(APP, "Escribe una dirección http(s) válida.", parent=self.top)
        self.result = (self.rev.get(self.v["kind"].get(), "otro"), self.v["title"].get().strip()[:200] or url,
                       url, self.v["note"].get().strip()[:300])
        self.top.destroy()


class App:
    def __init__(self):
        self.settings, self.profile, self._mtime = Settings.load(), None, None
        self.q, self.runner = queue.Queue(), None
        self.detected, self._det_key, self._attempted, self._rows = None, None, {}, {}
        r = self.root = tk.Tk()
        r.title(APP)
        r.geometry("960x620")
        r.minsize(840, 520)
        self.status = tk.StringVar(value="Listo")
        ttk.Label(r, textvariable=self.status, anchor="w", relief="sunken", padding=(8, 2)).pack(side="bottom", fill="x")
        self._build_menu()
        self._build_body()
        r.protocol("WM_DELETE_WINDOW", self.quit)
        r.bind("<FocusIn>", lambda e: self._reload_if_changed())
        r.bind("<Control-n>", lambda e: self.new_game())
        r.bind("<Control-r>", lambda e: self.rec_macro())
        r.bind("<Control-s>", lambda e: self.commit_game_tab())
        self.refresh_games(self.settings.last_game)
        r.after(100, self._poll)
        r.after(1500, self._detect_tick)

    # ---------- construcción ----------
    def _build_menu(self):
        bar = tk.Menu(self.root)
        self.root.config(menu=bar)

        def sub(label, items):
            m = tk.Menu(bar, tearoff=0)
            bar.add_cascade(label=label, menu=m)
            for it in items:
                if it is None:
                    m.add_separator()
                else:
                    m.add_command(label=it[0], command=it[1], accelerator=it[2] if len(it) > 2 else "")

        sub("Archivo", [("Nuevo juego…", self.new_game, "Ctrl+N"), ("Duplicar juego…", self.duplicate_game),
                        ("Renombrar juego…", self.rename_game), ("Eliminar juego", self.delete_game), None,
                        ("Importar juego…", self.import_game), ("Exportar juego…", self.export_game), None,
                        ("Salir", self.quit)])
        sub("Macros", [("Grabar nueva macro…", self.rec_macro, "Ctrl+R"), ("Reproducir", self.play_macro),
                       ("Punto de inicio…", self.pick_macro_origin), ("Renombrar…", self.rename_macro),
                       ("Eliminar", self.delete_macro)])
        sub("Herramientas", [("Nuevo autoclick…", lambda: self.edit_preset(None, "click")),
                             ("Nuevo «mantener pulsado»…", lambda: self.edit_preset(None, "hold")), None,
                             ("Selector de píxel", self.pixel_tool), ("Abrir overlay del juego", self.open_overlay), None,
                             ("Actualizar información del juego", self.refresh_info),
                             ("Crear perfil del juego detectado", self.create_from_detected)])
        sub("Configuración", [("Preferencias…", lambda: self.tabs.select(self.settings_tab))])
        sub("Ayuda", [("Atajos de teclado", lambda: messagebox.showinfo(APP, KEYS_HELP, parent=self.root)),
                      ("Acerca de", lambda: messagebox.showinfo(
                          APP, "MacroLab: macros, autoclick y overlay para juegos. Uso personal.\n\n"
                               "Tus datos están en la carpeta del programa: profiles/ y settings.json.", parent=self.root))])

    def _buttons(self, parent, items):
        fr = ttk.Frame(parent)
        fr.pack(fill="x", pady=(4, 0))
        for text, cmd in items:
            ttk.Button(fr, text=text, command=cmd).pack(side="left", padx=(0, 6))
        return fr

    def _table(self, parent, cols):
        fr = ttk.Frame(parent)
        fr.pack(fill="both", expand=True)
        tree = ttk.Treeview(fr, columns=[c[0] for c in cols[1:]], selectmode="browse")
        tree.heading("#0", text=cols[0][1])
        tree.column("#0", width=cols[0][2])
        for key, text, w in cols[1:]:
            tree.heading(key, text=text)
            tree.column(key, width=w, anchor="w")
        sb = ttk.Scrollbar(fr, command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return tree

    def _build_body(self):
        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.Frame(pw, padding=(0, 0, 6, 0))
        pw.add(left, weight=0)
        ttk.Label(left, text="Juegos", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.games = tk.Listbox(left, exportselection=False, width=24, activestyle="none")
        self.games.pack(fill="both", expand=True, pady=4)
        self.games.bind("<<ListboxSelect>>", self.on_select)
        self._buttons(left, [("+ Nuevo", self.new_game), ("Eliminar", self.delete_game)])
        right = ttk.Frame(pw)
        pw.add(right, weight=1)
        self.tabs = nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True)

        t = ttk.Frame(nb, padding=12)                                   # --- Juego
        nb.add(t, text="Juego")
        self.win_var = tk.StringVar()
        ttk.Label(t, text="Ventana del juego (parte del título; vacío = pantalla completa)").pack(anchor="w")
        ttk.Entry(t, textvariable=self.win_var).pack(fill="x", pady=(2, 10))
        ttk.Label(t, text="Notas").pack(anchor="w")
        self.notes = tk.Text(t, height=8, wrap="word")
        self.notes.pack(fill="both", expand=True, pady=(2, 8))
        self.summary = ttk.Label(t, foreground="gray")
        self.summary.pack(anchor="w")
        self._buttons(t, [("Guardar cambios", self.commit_game_tab), ("Abrir overlay", self.open_overlay)])

        t = ttk.Frame(nb, padding=12)                                   # --- Información
        nb.add(t, text="Información")
        self.det_var = tk.StringVar(value="Detección: pon un juego en primer plano y MacroLab lo reconocerá.")
        ttk.Label(t, textvariable=self.det_var, justify="left", wraplength=620, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.info_text = tk.Text(t, height=12, wrap="word", state="disabled")
        self.info_text.pack(fill="x", pady=6)
        self.threads_tree = self._table(t, [("", "Hilos de foros y enlaces guardados (★ = fijados)", 380), ("tipo", "Tipo", 90),
                                            ("fuente", "Fuente", 110), ("fecha", "Fecha", 90)])
        self._buttons(t, [("↻ Actualizar", self.refresh_info), ("Abrir", self.open_link), ("★ Fijar", self.pin_link),
                          ("+ Enlace…", self.add_link), ("Quitar", self.remove_link)])
        fr = self._buttons(t, [("Crear perfil del juego detectado", self.create_from_detected)])
        mb = ttk.Menubutton(fr, text="Buscar en Reddit (navegador) ▾")
        menu = tk.Menu(mb, tearoff=0)
        mb["menu"] = menu
        for kind in ("config", "rendimiento", "mapa"):
            menu.add_command(label=knowledge.KIND_LABELS[kind], command=lambda k=kind: self.reddit_search(k))
        mb.pack(side="left")

        t = ttk.Frame(nb, padding=12)                                   # --- Macros
        nb.add(t, text="Macros")
        self.macro_tree = self._table(t, [("", "Nombre", 240), ("eventos", "Eventos", 80), ("dur", "Duración", 90), ("punto", "Punto de inicio", 140)])
        self._buttons(t, [("● Grabar…", self.rec_macro), ("▶ Reproducir", self.play_macro), ("Punto…", self.pick_macro_origin),
                          ("Renombrar…", self.rename_macro), ("Eliminar", self.delete_macro), ("■ Detener", self.stop_run)])

        t = ttk.Frame(nb, padding=12)                                   # --- Autoclick / mantener
        nb.add(t, text="Autoclick y mantener")
        self.preset_tree = self._table(t, [("", "Nombre", 200), ("tipo", "Tipo", 90), ("detalle", "Detalle", 300), ("tecla", "Tecla", 60)])
        self._buttons(t, [("+ Autoclick…", lambda: self.edit_preset(None, "click")), ("+ Mantener…", lambda: self.edit_preset(None, "hold")),
                          ("Editar…", self.edit_selected_preset), ("Eliminar", self.delete_preset),
                          ("▶ Probar", self.test_preset), ("■ Detener", self.stop_run)])

        t = ttk.Frame(nb, padding=12)                                   # --- Reglas (avanzado)
        nb.add(t, text="Reglas (avanzado)")
        ttk.Label(t, text="Regiones de pantalla y reglas «si pasa X, haz Y» (JSON). Requiere requirements-vision.txt.").pack(anchor="w")
        self.rules_text = tk.Text(t, wrap="none", font=("Consolas", 10))
        self.rules_text.pack(fill="both", expand=True, pady=6)
        self._buttons(t, [("Guardar reglas", self.save_rules)])

        t = self.settings_tab = ttk.Frame(nb, padding=12)               # --- Configuración
        nb.add(t, text="Configuración")
        s = self.settings
        self.sv = {"countdown": tk.StringVar(value=str(s.countdown)), "toggle_hotkey": tk.StringVar(value=s.toggle_hotkey),
                   "overlay_alpha": tk.StringVar(value=str(s.overlay_alpha)),
                   "admin_on_start": tk.BooleanVar(value=s.admin_on_start), "admin_overlay": tk.BooleanVar(value=s.admin_overlay),
                   "auto_detect": tk.BooleanVar(value=s.auto_detect), "auto_create": tk.BooleanVar(value=s.auto_create),
                   "online_lookup": tk.BooleanVar(value=s.online_lookup), "scan_modules": tk.BooleanVar(value=s.scan_modules)}
        grid = ttk.Frame(t)
        grid.pack(anchor="w")
        for i, (label, w) in enumerate([
                ("Cuenta atrás antes de ejecutar (s)", ttk.Spinbox(grid, from_=0, to=10, textvariable=self.sv["countdown"], width=6)),
                ("Tecla de encendido por defecto", ttk.Entry(grid, textvariable=self.sv["toggle_hotkey"], width=8)),
                ("Opacidad del overlay (0.3 – 1.0)", ttk.Spinbox(grid, from_=0.3, to=1.0, increment=0.05, textvariable=self.sv["overlay_alpha"], width=6))]):
            ttk.Label(grid, text=label).grid(row=i, column=0, sticky="w", pady=4)
            w.grid(row=i, column=1, padx=10, sticky="w")
        ttk.Checkbutton(t, text="Abrir MacroLab siempre como administrador (pide UAC)", variable=self.sv["admin_on_start"]).pack(anchor="w", pady=(10, 0))
        ttk.Checkbutton(t, text="Abrir el overlay como administrador", variable=self.sv["admin_overlay"]).pack(anchor="w")
        for key, text in (("auto_detect", "Detectar automáticamente el juego en primer plano"),
                          ("auto_create", "Crear el perfil solo para juegos de Steam / Epic / GOG / Riot / EA / Ubisoft"),
                          ("online_lookup", "Buscar información en internet (envía el nombre del juego a Steam, PCGamingWiki y tus foros)"),
                          ("scan_modules", "Leer los módulos del juego para ver DirectX/Vulkan (opcional; algunos antitrampas lo vigilan)")):
            ttk.Checkbutton(t, text=text, variable=self.sv[key]).pack(anchor="w", pady=(10, 0) if key == "auto_detect" else 0)
        ttk.Label(t, text="Foros propios (RSS/Atom): una URL https por línea, con {query} donde va la búsqueda").pack(anchor="w", pady=(10, 0))
        self.feeds_text = tk.Text(t, height=3, width=70)
        self.feeds_text.pack(anchor="w")
        self.feeds_text.insert("1.0", "\n".join(s.forum_feeds))
        ttk.Label(t, text="Ahora mismo: " + ("ejecutándose como administrador" if is_admin() else "sin permisos de administrador"),
                  foreground="gray").pack(anchor="w", pady=10)
        self._buttons(t, [("Guardar configuración", self.save_settings), ("Reiniciar como administrador", self.restart_admin)])

    # ---------- utilidades ----------
    def say(self, msg):
        self.status.set(msg)

    def err(self, e):
        messagebox.showerror(APP, str(e), parent=self.root)

    def ask(self, prompt, initial=""):
        v = simpledialog.askstring(APP, prompt, initialvalue=initial, parent=self.root)
        return v.strip() if v else None

    def need_game(self):
        if not self.profile:
            messagebox.showinfo(APP, "Crea o elige un juego primero (Archivo → Nuevo juego).", parent=self.root)
        return bool(self.profile)

    def sel(self, tree, what="un elemento de la lista"):
        s = tree.selection()
        if not s:
            self.say(f"Elige {what} primero.")
            return None
        return str(s[0])

    def save(self, msg="Guardado"):
        self.profile.save()
        self._mtime = store.mtime(self.profile.name)
        if msg:
            self.say(msg)

    def _poll(self):                                   # los hilos dejan aquí lo que quieren mostrar
        while True:
            try:
                fn = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as e:
                self.say(f"Error: {e}")
        self.root.after(100, self._poll)

    def _pick(self, current):
        self.root.withdraw()                           # para ver el juego debajo del selector
        try:
            return pick_point(self.root, current)
        finally:
            self.root.deiconify()

    def _reload_if_changed(self):                      # p. ej. si el overlay guardó cambios
        if self.profile and store.mtime(self.profile.name) != self._mtime:
            self.load_game(self.profile.name)
            self.say("Perfil recargado: cambió en disco.")

    # ---------- juegos ----------
    def refresh_games(self, select=None):
        names = store.list_games()
        self.games.delete(0, "end")
        for n in names:
            self.games.insert("end", n)
        pick = select if select in names else (names[0] if names else None)
        if pick:
            i = names.index(pick)
            self.games.selection_set(i)
            self.games.see(i)
            self.load_game(pick)
        else:
            self.profile = None
            self.refresh_views()

    def on_select(self, _event=None):
        s = self.games.curselection()
        if s:
            self.commit_game_tab(quiet=True)
            self.load_game(self.games.get(s[0]))

    def load_game(self, name):
        try:
            self.profile = store.load_game(name)
        except ValueError as e:
            self.profile = None
            self.err(e)
        else:
            self._mtime = store.mtime(name)
            self.settings.last_game = name
        self.refresh_views()

    def commit_game_tab(self, quiet=False):
        if not self.profile:
            return
        self.profile.window_title = self.win_var.get().strip()
        self.profile.notes = self.notes.get("1.0", "end").strip()
        self.save("Guardado" if not quiet else self.status.get())

    def refresh_views(self):
        p = self.profile
        self.root.title(f"{APP} — {p.name}" if p else APP)
        self.win_var.set(p.window_title if p else "")
        self.notes.delete("1.0", "end")
        self.rules_text.delete("1.0", "end")
        for tree in (self.macro_tree, self.preset_tree):
            tree.delete(*tree.get_children())
        if not p:
            self.summary.config(text="Crea un juego con «+ Nuevo» o en Archivo → Nuevo juego")
            self._refresh_info_views()
            return
        self.notes.insert("1.0", p.notes)
        for n, ev in p.macros.items():
            o = p.origins.get(n)
            self.macro_tree.insert("", "end", iid=n, text=n, values=(
                len(ev), f"{sum(e.get('dt', 0) for e in ev):.1f} s", f"{o[0]}, {o[1]}" if o else "donde se grabó"))
        for n, c in p.presets.items():
            self.preset_tree.insert("", "end", iid=n, text=n, values=(
                "Autoclick" if c.get("type") == "click" else "Mantener", tools.describe(c), (c.get("hotkey") or "").upper()))
        self.rules_text.insert("1.0", json.dumps({"regions": p.regions, "rules": p.rules}, indent=2, ensure_ascii=False))
        self.summary.config(text=f"{len(p.macros)} macros · {len(p.presets)} presets · {len(p.rules)} reglas · {len(p.links)} enlaces")
        self._refresh_info_views()

    def new_game(self):
        name = self.ask("Nombre del juego:")
        if not name:
            return
        title = self.ask("Parte del título de su ventana (opcional, ayuda a las capturas):", "")
        try:
            store.create_game(name, title or "")
        except ValueError as e:
            return self.err(e)
        self.commit_game_tab(quiet=True)
        self.refresh_games(name)
        self.say(f"Juego «{name}» creado")

    def duplicate_game(self):
        if not self.need_game():
            return
        self.commit_game_tab(quiet=True)
        name = self.ask("Nombre de la copia:", f"{self.profile.name} (copia)")
        if name:
            try:
                store.duplicate_game(self.profile.name, name)
            except ValueError as e:
                return self.err(e)
            self.refresh_games(name)

    def rename_game(self):
        if not self.need_game():
            return
        self.commit_game_tab(quiet=True)
        name = self.ask("Nuevo nombre:", self.profile.name)
        if name and name != self.profile.name:
            try:
                store.rename_game(self.profile.name, name)
            except ValueError as e:
                return self.err(e)
            self.refresh_games(name)

    def delete_game(self):
        if not self.need_game():
            return
        name = self.profile.name
        if messagebox.askyesno(APP, f"¿Eliminar «{name}» con todas sus macros y presets?", parent=self.root):
            store.delete_game(name)
            self.profile = None
            self.refresh_games()
            self.say(f"«{name}» eliminado")

    def import_game(self):
        path = filedialog.askopenfilename(parent=self.root, title="Importar juego", filetypes=[("Juego MacroLab", "*.json")])
        if path:
            try:
                p = store.import_game(path)
            except ValueError as e:
                return self.err(e)
            self.refresh_games(p.name)
            self.say(f"Importado como «{p.name}»")

    def export_game(self):
        if not self.need_game():
            return
        self.commit_game_tab(quiet=True)
        path = filedialog.asksaveasfilename(parent=self.root, title="Exportar juego", defaultextension=".json",
                                            initialfile=f"{self.profile.name}.json", filetypes=[("Juego MacroLab", "*.json")])
        if path:
            store.export_game(self.profile.name, path)
            self.say(f"Exportado a {path}")

    # ---------- macros ----------
    def rec_macro(self):
        if not self.need_game():
            return
        name = self.ask("Nombre de la macro:")
        if not name:
            return
        if name in self.profile.macros and not messagebox.askyesno(APP, f"Ya existe «{name}». ¿Reemplazarla?", parent=self.root):
            return
        self.root.withdraw()
        note = tk.Toplevel(self.root)
        note.overrideredirect(True)
        note.attributes("-topmost", True)
        note.geometry("+20+20")
        tk.Label(note, text="● Grabando — pulsa F9 para terminar", bg="#b3261e", fg="white", padx=12, pady=6,
                 font=("Segoe UI", 10, "bold")).pack()

        def work():
            try:
                from .inputs import record
                time.sleep(0.6)                        # deja pasar el clic del botón
                events, error = record(), None
            except Exception as e:
                events, error = None, e
            self.q.put(lambda: self._rec_done(name, events, note, error))
        Thread(target=work, daemon=True).start()

    def _rec_done(self, name, events, note, error=None):
        note.destroy()
        self.root.deiconify()
        if error:
            return self.err(error)
        if not events:
            return self.say("No se grabó nada.")
        self.profile.macros[name] = events
        self.save(f"Macro «{name}» guardada ({len(events)} eventos)")
        self.refresh_views()

    def play_macro(self):
        if not self.need_game():
            return
        name = self.sel(self.macro_tree, "una macro")
        if not name:
            return
        events, origin, cd = self.profile.macros[name], self.profile.origins.get(name), self.settings.countdown

        def job(stop):
            from .inputs import play
            if stop.wait(cd):                          # cuenta atrás: tiempo para pasar a la ventana del juego
                return
            play(events, 1.0, stop, origin)
        self._run_bg(f"«{name}» empieza en {cd} s", job)

    def pick_macro_origin(self):
        if not self.need_game():
            return
        name = self.sel(self.macro_tree, "una macro")
        if not name:
            return
        res = self._pick(self.profile.origins.get(name))
        if res:
            point = res[1]
            if point:
                self.profile.origins[name] = list(point)
            else:
                self.profile.origins.pop(name, None)
            self.save("Punto de inicio actualizado")
            self.refresh_views()

    def rename_macro(self):
        if not self.need_game():
            return
        old = self.sel(self.macro_tree, "una macro")
        new = self.ask("Nuevo nombre:", old) if old else None
        if new and new != old:
            try:
                store.rename_macro(self.profile, old, new)
            except ValueError as e:
                return self.err(e)
            self.save()
            self.refresh_views()

    def delete_macro(self):
        if not self.need_game():
            return
        name = self.sel(self.macro_tree, "una macro")
        if name and messagebox.askyesno(APP, f"¿Eliminar la macro «{name}»?", parent=self.root):
            store.delete_macro(self.profile, name)
            self.save(f"Macro «{name}» eliminada")
            self.refresh_views()

    # ---------- presets ----------
    def edit_selected_preset(self):
        name = self.sel(self.preset_tree, "un preset")
        if name:
            self.edit_preset(name)

    def edit_preset(self, name, kind="click"):
        if not self.need_game():
            return
        presets = self.profile.presets
        d = PresetDialog(self.root, self.settings, name, presets.get(name), kind, self._pick, set(presets))
        if not d.result:
            return
        new, cfg = d.result
        if name and name != new:
            store.rename_key(presets, name, new)
        presets[new] = cfg
        self.save(f"Preset «{new}» guardado")
        self.refresh_views()

    def delete_preset(self):
        if not self.need_game():
            return
        name = self.sel(self.preset_tree, "un preset")
        if name and messagebox.askyesno(APP, f"¿Eliminar «{name}»?", parent=self.root):
            self.profile.presets.pop(name, None)
            self.save(f"Preset «{name}» eliminado")
            self.refresh_views()

    def test_preset(self):
        if not self.need_game():
            return
        name = self.sel(self.preset_tree, "un preset")
        if not name:
            return
        cfg, cd = self.profile.presets[name], self.settings.countdown

        def job(stop):
            tools.launch(cfg, log=lambda m: self.q.put(lambda: self.say(m.replace("\n", "  ·  "))), countdown=cd, stop=stop)
        self._run_bg(f"Preset «{name}»", job)

    # ---------- ejecución en segundo plano ----------
    def _run_bg(self, label, job):
        if self.runner and self.runner[0].is_alive():
            return self.say("Ya hay algo en ejecución: detenlo primero (botón Detener o F12).")
        stop = Event()

        def work():
            msg, hk = "Terminado", None
            try:
                from pynput import keyboard
                hk = keyboard.GlobalHotKeys({"<f12>": stop.set})
                hk.start()
                job(stop)
            except Exception as e:
                msg = f"Error: {e}"
            finally:
                if hk:
                    hk.stop()
            self.q.put(lambda: self.say(msg))
        th = Thread(target=work, daemon=True)
        self.runner = (th, stop)
        th.start()
        self.say(f"{label}… (F12 para detener)")

    def stop_run(self):
        if self.runner and self.runner[0].is_alive():
            self.runner[1].set()
            self.say("Detenido.")
        else:
            self.say("No hay nada en ejecución.")

    # ---------- herramientas, reglas y ajustes ----------
    def pixel_tool(self):
        res = self._pick(None)
        if res and res[1]:
            text = f"{res[1][0]}, {res[1][1]}"
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.say(f"Píxel {text} (copiado al portapapeles)")

    def open_overlay(self):
        if not self.need_game():
            return
        self.commit_game_tab(quiet=True)
        cmd = [sys.executable, str(MAIN), "overlay", self.profile.name]
        if not self.settings.admin_overlay:
            cmd.append("--no-admin")
        subprocess.Popen(cmd, cwd=os.getcwd())
        self.say("Overlay abierto. Lo que cambies allí se recarga aquí al volver.")

    def save_rules(self):
        if not self.need_game():
            return
        try:
            data = json.loads(self.rules_text.get("1.0", "end"))
            if not (isinstance(data, dict) and isinstance(data.get("regions", {}), dict) and isinstance(data.get("rules", []), list)):
                raise ValueError("debe ser un objeto con «regions» (objeto) y «rules» (lista)")
        except ValueError as e:
            return self.err(f"JSON no válido: {e}")
        self.profile.regions, self.profile.rules = data.get("regions", {}), data.get("rules", [])
        self.save("Reglas guardadas")
        self.refresh_views()

    def save_settings(self):
        sv = self.sv
        try:
            s = Settings(countdown=sv["countdown"].get(), toggle_hotkey=sv["toggle_hotkey"].get(),
                         overlay_alpha=sv["overlay_alpha"].get(), admin_on_start=sv["admin_on_start"].get(),
                         admin_overlay=sv["admin_overlay"].get(), auto_detect=sv["auto_detect"].get(), auto_create=sv["auto_create"].get(),
                         online_lookup=sv["online_lookup"].get(), scan_modules=sv["scan_modules"].get(),
                         forum_feeds=self.feeds_text.get("1.0", "end").splitlines(), last_game=self.settings.last_game).validate()
        except ValueError as e:
            return self.err(e)
        s.save()
        self.settings = s
        self.say("Configuración guardada")

    def restart_admin(self):
        if is_admin():
            return self.say("Ya estás como administrador.")
        if messagebox.askyesno(APP, "MacroLab se cerrará y se abrirá de nuevo con permisos de administrador. ¿Continuar?", parent=self.root):
            self.commit_game_tab(quiet=True)
            self.settings.save()
            ensure_admin(self.say)

    # ---------- detección del juego e información ----------
    def _detect_tick(self):
        try:
            if self.settings.auto_detect:
                snap = detect.foreground_snapshot(self.settings.scan_modules)
                if snap:
                    self._on_snapshot(snap)
        except Exception as e:
            self.say(f"Detección: {e}")
        finally:
            self.root.after(2000, self._detect_tick)

    def _on_snapshot(self, snap):
        if not snap["exe_name"]:                       # ventana de un proceso que no se puede leer (¿juego como administrador?)
            if not self.detected:
                self.det_var.set(f"No pude leer el proceso de «{snap['title'][:40]}». Si el juego corre como "
                                 "administrador, abre MacroLab también como administrador (Configuración).")
            return
        ident = detect.identify_local(snap)
        if not ident:
            return                                     # navegador, explorador...: no es un juego
        key = (snap["exe_path"], snap["mode"], tuple(snap["resolution"]), snap["refresh_hz"], tuple(snap.get("apis") or ()))
        if key == self._det_key:
            return
        self._det_key = key
        self.detected = {"snap": snap, "ident": ident}
        match = store.find_game(ident, snap["exe_name"])
        if match is None and ident["confident"] and self.settings.auto_create:
            match = self._create_detected()
        self._show_detected(match)
        if match:
            if not self.profile or self.profile.name != match:
                self.commit_game_tab(quiet=True)
                self.refresh_games(match)
            self._remember_run()
            self._auto_refresh_info()

    def _create_detected(self):
        ident, snap = self.detected["ident"], self.detected["snap"]
        name = store.unique_name(store.safe_name(ident["name"]))
        p = store.create_game(name)
        p.info = {"name": ident["name"], "steam_appid": ident["steam_appid"], "exe": snap["exe_name"]}
        p.save()
        self.say(f"Perfil «{name}» creado automáticamente")
        return name

    def create_from_detected(self):
        if not self.detected:
            return self.say("Todavía no se detectó ningún juego: ponlo en primer plano unos segundos.")
        ident, snap = self.detected["ident"], self.detected["snap"]
        self.commit_game_tab(quiet=True)
        name = store.find_game(ident, snap["exe_name"]) or self._create_detected()
        self.refresh_games(name)
        self._remember_run()
        self._show_detected(name)
        self._auto_refresh_info()

    def _show_detected(self, match):
        ident, snap = self.detected["ident"], self.detected["snap"]
        launcher = f" ({ident['launcher']})" if ident["launcher"] else ""
        perfil = f" — perfil «{match}»" if match else " — sin perfil: pulsa «Crear perfil del juego detectado»"
        self.det_var.set(f"Detectado: {ident['name']}{launcher}{perfil}\n{detect.describe_run(detect.run_summary(snap))}")

    def _remember_run(self):
        """Guarda en el perfil cómo corre el juego (solo si cambió algo, para no escribir a cada vistazo)."""
        if not self.profile or not self.detected:
            return
        ident, snap, info = self.detected["ident"], self.detected["snap"], self.profile.info
        run = detect.run_summary(snap)
        old = {k: v for k, v in (info.get("last_run") or {}).items() if k != "seen"}
        if run == old and info.get("exe") == snap["exe_name"]:
            return
        new = dict(info, exe=snap["exe_name"], last_run=dict(run, seen=datetime.now().isoformat(timespec="seconds")))
        if ident["steam_appid"] and not info.get("steam_appid"):
            new["steam_appid"] = ident["steam_appid"]
        new.setdefault("name", ident["name"])
        self.profile.info = new
        self.save(None)
        self._refresh_info_views()

    def _auto_refresh_info(self):
        p = self.profile
        if not p or not self.settings.online_lookup or not knowledge.is_stale(p.info):
            return
        if time.time() - self._attempted.get(p.name, 0) < 600:      # no insistir si acaba de fallar
            return
        self._attempted[p.name] = time.time()
        self.refresh_info(auto=True)

    def refresh_info(self, auto=False):
        if not self.need_game():
            return
        if not self.settings.online_lookup:
            return self.say("La búsqueda en internet está desactivada (Configuración).")
        name, info, st = self.profile.name, copy.deepcopy(self.profile.info), self.settings

        def work():
            try:
                new, errors = knowledge.refresh_info(info, name, st)
            except Exception as e:
                msg = f"Error al buscar información: {e}"
                self.q.put(lambda: self.say(msg))
                return
            self.q.put(lambda: self._info_done(name, new, errors, auto))
        Thread(target=work, daemon=True).start()
        self.say("Buscando información en Steam, PCGamingWiki y foros…")

    def _info_done(self, name, new, errors, auto=False):
        if self.profile and self.profile.name == name:
            self.profile.info = knowledge.merge_info(self.profile.info, new)
            self.save(None)
            self._refresh_info_views()
        else:                                          # mientras tanto cambiaste de juego
            try:
                p = store.load_game(name)
            except ValueError:
                return
            p.info = knowledge.merge_info(p.info, new)
            p.save()
        self.say(f"Información de «{name}» actualizada ({len(new.get('threads', []))} hilos)"
                 + (f" · avisos: {'; '.join(errors)}" if errors else ""))
        if errors and not auto:
            messagebox.showwarning(APP, "Algunas fuentes fallaron:\n\n• " + "\n• ".join(errors), parent=self.root)

    def _refresh_info_views(self):
        p = self.profile
        self.info_text.config(state="normal")
        self.info_text.delete("1.0", "end")
        if p:
            self.info_text.insert("1.0", knowledge.render_info(p.info))
        self.info_text.config(state="disabled")
        tree = self.threads_tree
        tree.delete(*tree.get_children())
        self._rows = {}
        if not p:
            return
        entries = [(f"L{i}", True, e, i) for i, e in enumerate(p.links)] + \
                  [(f"T{i}", False, e, i) for i, e in enumerate(p.info.get("threads", []))]
        for iid, pinned, e, i in entries:
            self._rows[iid] = (pinned, e, i)
            tree.insert("", "end", iid=iid, text=("★ " if pinned else "") + (e.get("title") or e.get("url", "")),
                        values=(knowledge.KIND_LABELS.get(e.get("kind"), "Otro"), e.get("source", ""),
                                (e.get("date") or e.get("added") or "")[:10]))

    def _selected_row(self):
        iid = self.sel(self.threads_tree, "un hilo o enlace")
        return self._rows.get(iid) if iid else None

    def open_link(self):
        row = self._selected_row()
        if row:
            url = sources.safe_url(row[1].get("url"))
            webbrowser.open(url) if url else self.say("Ese enlace no es válido.")

    def pin_link(self):
        if not self.need_game():
            return
        row = self._selected_row()
        if not row:
            return
        pinned, e, _ = row
        if pinned or any(link["url"] == e["url"] for link in self.profile.links):
            return self.say("Ese enlace ya está fijado.")
        self.profile.links.append({"kind": e.get("kind", "otro"), "title": e.get("title", ""), "url": e["url"], "note": "",
                                   "source": e.get("source", ""), "added": datetime.now().isoformat(timespec="seconds")})
        self.save("Enlace fijado")
        self._refresh_info_views()

    def add_link(self):
        if not self.need_game():
            return
        d = LinkDialog(self.root)
        if d.result:
            kind, title, url, note = d.result
            self.profile.links.append({"kind": kind, "title": title, "url": url, "note": note, "source": "manual",
                                       "added": datetime.now().isoformat(timespec="seconds")})
            self.save("Enlace guardado")
            self._refresh_info_views()

    def remove_link(self):
        if not self.need_game():
            return
        row = self._selected_row()
        if not row:
            return
        pinned, _, i = row
        del (self.profile.links if pinned else self.profile.info["threads"])[i]
        self.save("Quitado")
        self._refresh_info_views()

    def reddit_search(self, kind):
        if self.need_game():
            name = self.profile.info.get("name") or self.profile.name
            webbrowser.open(sources.reddit_search_url(knowledge.KIND_QUERIES[kind].format(game=name), rss=False))

    def quit(self):
        self.commit_game_tab(quiet=True)
        self.settings.save()
        if self.runner and self.runner[0].is_alive():
            self.runner[1].set()
        self.root.destroy()


def run_app():
    App().root.mainloop()
