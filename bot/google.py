"""Búsqueda en Google con tu Chrome real (Playwright).

Por qué así y no con HTTP plano: Google exige JavaScript y cookies, y una
petición simple devuelve una página vacía. Y por qué no DuckDuckGo: su índice
es americano, los carros chinos que se vendieron en Venezuela no existen allá,
así que no aparecen ni los números ni los listados de las casas de repuesto.

Se usa tu perfil de Chrome (`Default`), con tus cookies y tu sesión de Google.
Eso es lo que evita el captcha: Google ve un navegador normal con historial,
no un robot desde una IP desconocida.

Requisitos:
  * Chrome cerrado mientras corre el bot (si está abierto, el perfil se bloquea
    y se usa un perfil aparte en `datos/chrome_perfil`).
  * `pip install playwright` (ya instalado en esta máquina).

Uso:
    python google.py "bomba de agua chery x1 numero de pieza"
    python google.py --perfil auto --visible "pastillas de freno jac arena"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

PERFIL_PROPIO = Path(__file__).resolve().parent / "datos" / "chrome_perfil"

# Extrae los resultados orgánicos: título, enlace y texto del bloque.
# El texto es lo que importa: los listados publican ahí
# «Número de pieza 473H-1307010 · Modelo arauca / x1 / qq6».
JS_RESULTADOS = """
() => {
  const out = [];
  document.querySelectorAll('a h3').forEach(h => {
    const a = h.closest('a');
    if (!a || !a.href) return;
    let b = h.closest('div.g, div.MjjYud, div[data-hveid]');
    if (!b) b = h.parentElement && h.parentElement.parentElement;
    const cite = b ? b.querySelector('cite') : null;
    out.push({
      titulo: h.innerText.trim(),
      url: a.href,
      cite: cite ? cite.innerText.trim() : '',
      texto: (b ? b.innerText : '').replace(/\\s+/g, ' ').trim().slice(0, 800)
    });
  });
  return out;
}
"""

# Playwright se delata con navigator.webdriver; se neutraliza antes de cargar.
JS_ANTIDETECCION = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
"""


@dataclass
class Resultado:
    titulo: str
    url: str
    texto: str

    def fila(self) -> dict:
        return {"titulo": self.titulo, "url": self.url, "texto": self.texto}


def _url_limpia(url: str, cite: str) -> str:
    """Devuelve la URL real del resultado.

    Google envuelve los enlaces en /goto?url=<blob>, que no se puede decodificar
    sin su sesión. El bloque trae la URL visible en <cite>
    («https://www.facebook.com › groups › posts»), y con eso se reconstruye.
    """
    if "/goto?url=" not in url and "/url?q=" not in url:
        return url
    if cite:
        limpio = cite.replace(" › ", "/").replace("›", "/").strip()
        if not limpio.startswith("http"):
            limpio = "https://" + limpio.lstrip("/")
        return limpio
    return url


def chrome_instalado() -> str | None:
    """Ruta del chrome.exe, si está instalado."""
    candidatos = [
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ]
    for c in candidatos:
        if c.exists():
            return str(c)
    return None


def perfil_por_defecto() -> tuple[str, str] | None:
    """Devuelve (carpeta User Data, nombre del perfil) del perfil más usado."""
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data"
    if not base.exists():
        return None
    candidatos = [base / "Default"] + sorted(base.glob("Profile *"))
    mejores: list[tuple[float, Path]] = []
    for d in candidatos:
        pref = d / "Preferences"
        if pref.exists():
            mejores.append((pref.stat().st_mtime, d))
    if not mejores:
        return None
    mejores.sort(reverse=True)
    return str(base), mejores[0][1].name


def chrome_abierto() -> bool:
    """True si hay un chrome.exe corriendo (bloquea el perfil)."""
    import subprocess
    try:
        salida = subprocess.run(["tasklist"], capture_output=True, text=True,
                                timeout=15).stdout.lower()
    except Exception:
        return False
    return "chrome.exe" in salida


class Captcha(Exception):
    """Google pidió captcha: hay que resolverlo una vez con --visible."""


class PerfilOcupado(Exception):
    """Chrome está abierto y bloquea el perfil."""


class Bloqueado(Exception):
    """Google devolvió 403: no entrega resultados a este cliente."""


class Google:
    """Navegador persistente para consultar Google con tu perfil."""

    def __init__(self, headless: bool = True, hl: str = "es", gl: str = "ve",
                 perfil: str | None = "auto", visible: bool = False,
                 espera: int = 180):
        self.hl = hl
        self.gl = gl
        self._pw = None
        self._ctx = None
        self._page = None
        self.headless = headless and not visible
        self.perfil = perfil
        self.visible = visible
        self.espera = espera
        self.aviso = ""

    # ------------------------------------------------------------------ sesión
    def _abrir(self):
        if self._page is not None:
            return
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()

        # Primero se intenta la sesión permanente (sesion.py). Si está abierta,
        # se reutiliza tal cual: así no se pierde el inicio de sesión y Google
        # no vuelve a pedir captcha en cada corrida.
        try:
            import sesion as _sesion
            if _sesion.viva():
                self._ctx = self._pw.chromium.connect_over_cdp(
                    _sesion.CDP, timeout=15000)
                # connect_over_cdp devuelve un Browser: el contexto ya existe
                contexto = (self._ctx.contexts[0] if self._ctx.contexts
                            else self._ctx.new_context())
                self._page = (contexto.pages[0] if contexto.pages
                              else contexto.new_page())
                self._cdp = True
                self.aviso = ""
                return
        except Exception:
            pass

        carpeta, nombre = self._resolver_perfil()
        opciones = {
            "headless": self.headless,
            "locale": "es-VE",
            "user_agent": UA,
            "viewport": {"width": 1366, "height": 900},
            "ignore_default_args": ["--enable-automation"],
            "args": [
                "--disable-blink-features=AutomationControlled",
                f"--profile-directory={nombre}",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        }
        exe = chrome_instalado()
        if exe:
            opciones["executable_path"] = exe
        try:
            self._ctx = self._pw.chromium.launch_persistent_context(carpeta, **opciones)
        except Exception as exc:
            try:
                self._pw.stop()
            except Exception:
                pass
            self._pw = self._ctx = self._page = None
            if "Target page, context or browser has been closed" in str(exc) or "exitCode=21" in str(exc):
                raise PerfilOcupado(
                    "Chrome está abierto y bloquea el perfil. Ciérralo por completo "
                    "(todas las ventanas) y vuelve a intentar.") from None
            raise
        self._ctx.add_init_script(JS_ANTIDETECCION)
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()

    def _resolver_perfil(self) -> tuple[str, str]:
        """Elige el perfil: el tuyo si se puede, si no uno aparte del bot."""
        if self.perfil and self.perfil not in ("auto", ""):
            ruta = Path(self.perfil)
            if ruta.name.lower().startswith("profile") or ruta.name.lower() == "default":
                return str(ruta.parent), ruta.name
            return str(ruta), "Default"

        if self.perfil == "auto":
            detectado = perfil_por_defecto()
            if detectado and not chrome_abierto():
                return detectado
            if detectado and chrome_abierto():
                self.aviso = ("Chrome está abierto: se usa un perfil aparte del bot. "
                              "Ciérralo para usar tu sesión de Google.")
        PERFIL_PROPIO.mkdir(parents=True, exist_ok=True)
        return str(PERFIL_PROPIO), "Default"

    # ------------------------------------------------------------------ buscar
    def buscar(self, consulta: str, limite: int = 10,
               pausa: float = 1.2) -> list[Resultado]:
        self._abrir()
        url = "https://www.google.com/search?" + urllib.parse.urlencode(
            {"q": consulta, "hl": self.hl, "gl": self.gl,
             "num": str(max(limite, 10))})
        try:
            self._page.goto(url, wait_until="domcontentloaded", timeout=40000)
        except Exception:
            return []
        self._aceptar_cookies()
        time.sleep(pausa)
        if "/sorry/" in self._page.url:
            if self.visible:
                # Ventana abierta: se espera a que el usuario resuelva el captcha
                self.aviso = "Resuelve el captcha en la ventana abierta..."
                if self._esperar_captcha(self.espera):
                    self.aviso = ""
                else:
                    self.aviso = ("No se resolvió el captcha a tiempo. "
                                  "Vuelve a intentar con --visible.")
                    raise Captcha(self.aviso)
            else:
                self.aviso = ("Google pidió captcha. Abre el navegador con --visible, "
                              "resuélvelo una vez y vuelve a intentar.")
                raise Captcha(self.aviso)
        try:
            crudos = self._page.evaluate(JS_RESULTADOS)
        except Exception:
            return []
        if not crudos:
            # Sin resultados puede ser un 403 disfrazado: Google responde
            # «403. That's an error. Your client does not have permission».
            try:
                cuerpo = self._page.inner_text("body")[:600]
            except Exception:
                cuerpo = ""
            bajo = cuerpo.lower()
            if "403" in bajo and ("permission" in bajo or "error" in bajo):
                self.aviso = ("Google devolvió 403 a este cliente. "
                              "Se usa el buscador de respaldo.")
                raise Bloqueado(self.aviso)
        salida: list[Resultado] = []
        vistos: set[str] = set()
        for c in crudos or []:
            u = _url_limpia(c.get("url") or "", c.get("cite") or "")
            if not u.startswith("http") or u in vistos:
                continue
            vistos.add(u)
            salida.append(Resultado(c.get("titulo", ""), u, c.get("texto", "")))
            if len(salida) >= limite:
                break
        return salida

    def _esperar_captcha(self, segundos: int = 180) -> bool:
        """Espera a que el usuario resuelva el captcha en la ventana abierta."""
        fin = time.time() + segundos
        while time.time() < fin:
            time.sleep(2)
            try:
                if "/sorry/" not in self._page.url:
                    time.sleep(1.5)
                    return True
            except Exception:
                return False
        return False

    def _aceptar_cookies(self) -> None:
        for texto in ("Aceptar todo", "Accept all", "Acepto", "I agree"):
            try:
                boton = self._page.get_by_role("button", name=texto, exact=False)
                if boton.count() and boton.first.is_visible():
                    boton.first.click(timeout=3000)
                    time.sleep(0.6)
                    return
            except Exception:
                continue

    def cerrar(self) -> None:
        # Si la página vino de la sesión permanente, no se cierra: se suelta.
        # Cerrarla mataría el inicio de sesión y volvería el captcha.
        if getattr(self, "_cdp", False):
            try:
                self._pw.stop()
            except Exception:
                pass
            self._pw = self._ctx = self._page = None
            self._cdp = False
            return
        for obj in (self._ctx,):
            try:
                obj.close()
            except Exception:
                pass
        try:
            self._pw.stop()
        except Exception:
            pass
        self._pw = self._ctx = self._page = None

    def __enter__(self):
        self._abrir()
        return self

    def __exit__(self, *exc):
        self.cerrar()


def buscar(consulta: str, limite: int = 10, perfil: str | None = "auto",
           visible: bool = False, espera: int = 180) -> list[Resultado]:
    """Consulta puntual: abre, busca y cierra."""
    with Google(perfil=perfil, visible=visible, espera=espera) as g:
        return g.buscar(consulta, limite)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="Busca en Google con tu Chrome")
    ap.add_argument("consulta", nargs="+")
    ap.add_argument("--perfil", default="auto",
                    help="auto (tu perfil), ruta a User Data, o 'propio'")
    ap.add_argument("--visible", action="store_true",
                    help="mostrar el navegador (para resolver un captcha)")
    ap.add_argument("--limite", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    consulta = " ".join(args.consulta)
    perfil = None if args.perfil == "propio" else args.perfil
    with Google(perfil=perfil, visible=args.visible) as g:
        filas = g.buscar(consulta, args.limite)
        aviso = g.aviso

    if args.json:
        print(json.dumps([f.fila() for f in filas], ensure_ascii=False, indent=2))
    else:
        if aviso:
            print(f"[aviso] {aviso}\n")
        print(f"{len(filas)} resultado(s) para: {consulta}\n")
        for f in filas:
            print(f"  {f.titulo[:70]}")
            print(f"    {f.url[:100]}")
            print(f"    {f.texto[:150]}")
    return 0 if filas else 1


if __name__ == "__main__":
    raise SystemExit(main())
