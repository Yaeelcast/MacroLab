"""Permisos de administrador (Windows).

Si el juego corre como administrador, Windows ignora las teclas y clics de un programa
sin privilegios (UIPI). Por eso MacroLab puede relanzarse a sí mismo con UAC.
"""
import ctypes
import os
import subprocess
import sys


def is_admin() -> bool:
    if os.name != "nt":
        return hasattr(os, "geteuid") and os.geteuid() == 0
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """Relanza el programa pidiendo UAC. True si el usuario aceptó."""
    if os.name != "nt":
        return False
    args = [os.path.abspath(sys.argv[0])] + sys.argv[1:]
    shell = ctypes.windll.shell32
    shell.ShellExecuteW.restype = ctypes.c_void_p
    ret = shell.ShellExecuteW(None, "runas", sys.executable, subprocess.list2cmdline(args), os.getcwd(), 1)
    return (ret or 0) > 32


def ensure_admin(log=print) -> bool:
    """True si ya somos admin. Si no, pide UAC, abre otra ventana con permisos y cierra esta."""
    if is_admin():
        return True
    if os.name != "nt":
        log("Aviso: la elevación automática solo existe en Windows; sigo sin ella.")
        return False
    log("Pidiendo permisos de administrador (acepta el aviso de Windows)...")
    if relaunch_as_admin():
        sys.exit(0)
    log("No se concedió el permiso de administrador; sigo sin él.")
    return False
