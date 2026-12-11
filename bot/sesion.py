"""Sesión permanente del bot: un Chrome abierto que nunca se cierra.

Por qué existe: antes cada corrida abría su propio Chrome, hacía la búsqueda y
lo cerraba. Al cerrarse se perdía el estado y Google volvía a pedir captcha en
la siguiente corrida. Ahora hay UN Chrome abierto con el perfil del bot y un
puerto de depuración; todas las corridas se conectan a él con
`connect_over_cdp`, así la sesión se mantiene viva entre corridas.

Uso:
    python sesion.py            # abre la sesión y la deja abierta
    python sesion.py --estado   # dice si está abierta
    python sesion.py --cerrar   # la cierra
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PERFIL = Path(__file__).resolve().parent / "datos" / "chrome_perfil"
PUERTO = 9222
CDP = f"http://127.0.0.1:{PUERTO}"


def chrome_exe() -> str | None:
    for ruta in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if Path(ruta).exists():
            return ruta
    # En la nube no hay Chrome del sistema: se usa el Chromium de Playwright
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            ruta = p.chromium.executable_path
        if ruta and Path(ruta).exists():
            return ruta
    except Exception:
        pass
    return None


def viva(timeout: float = 2.0) -> bool:
    """¿Hay una sesión escuchando en el puerto?"""
    try:
        with urllib.request.urlopen(f"{CDP}/json/version", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def abrir(espera: float = 25.0) -> bool:
    """Abre Chrome con el perfil del bot y el puerto de depuración."""
    if viva():
        return True
    exe = chrome_exe()
    if not exe:
        print("No se encontró Chrome instalado.")
        return False
    PERFIL.mkdir(parents=True, exist_ok=True)
    args = [
        exe,
        f"--remote-debugging-port={PUERTO}",
        f"--user-data-dir={PERFIL}",
        "--profile-directory=Default",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "--start-maximized",
        "https://www.google.com/",
    ]
    subprocess.Popen(args, close_fds=True)
    fin = time.time() + espera
    while time.time() < fin:
        if viva():
            return True
        time.sleep(0.5)
    return False


def cerrar() -> bool:
    """Cierra la sesión por el propio puerto de depuración."""
    try:
        with urllib.request.urlopen(f"{CDP}/json/close", timeout=3):
            pass
    except Exception:
        pass
    try:
        subprocess.run(["taskkill", "/T", "/F", "/IM", "chrome.exe"],
                       capture_output=True, timeout=15)
        return True
    except Exception:
        return False


def pestanas() -> list[dict]:
    try:
        with urllib.request.urlopen(f"{CDP}/json/list", timeout=3) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return []


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="Sesión permanente del bot")
    ap.add_argument("--estado", action="store_true")
    ap.add_argument("--cerrar", action="store_true")
    args = ap.parse_args()

    if args.estado:
        print("abierta" if viva() else "cerrada")
        for p in pestanas():
            if p.get("type") == "page":
                print("  ", (p.get("url") or "")[:80])
        return 0

    if args.cerrar:
        print("cerrada" if cerrar() else "no se pudo cerrar")
        return 0

    if abrir():
        print(f"Sesión abierta en {CDP}")
        print(f"Perfil: {PERFIL}")
        print("Inicia sesión en Google en esa ventana. Queda abierta.")
        return 0
    print("No se pudo abrir la sesión.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
