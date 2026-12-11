"""Manos y mouse del bot: hacer clic, escribir, hacer scroll y arrastrar.

Por qué existe: los ojos leen, pero sin manos el bot no puede entrar a un
listado, aceptar el aviso de cookies, cargar las fotos que aparecen al hacer
scroll ni pasar a la página siguiente. Se queda mirando la primera pantalla.

Todo se apoya en Playwright sobre la misma página que ya usa `google.py`, así
que las manos y los ojos trabajan sobre el mismo navegador y la misma sesión.

Acciones:
  clic(texto|selector)      clic por texto visible o por selector CSS
  escribir(selector, texto) escribir en un campo, borrando lo anterior
  scroll(veces)             bajar para que carguen imágenes perezosas
  mover(x, y)               mover el mouse (dispara menús al pasar por encima)
  arrastrar(origen, fin)    arrastrar y soltar
  esperar(segundos)         pausa corta
  cerrar_popups()           cierra avisos de cookies y modales

Uso:
    python manos.py --url https://autopartsjr.com.ve/ --scroll 5 --cerrar-popups
    python manos.py --url https://listado.mercadolibre.com.ve/palier-chery-x1 --clic "Siguiente"
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from typing import Any

# Textos típicos de avisos de cookies y modales en sitios de repuestos
POPUPS = (
    "Aceptar todo", "Accept all", "Aceptar", "Acepto", "I agree",
    "Aceptar cookies", "Entendido", "Got it", "Cerrar", "Close",
    "No, gracias", "Ahora no", "Más tarde",
)


@dataclass
class Manos:
    """Acciones sobre una página de Playwright."""

    page: Any

    # ------------------------------------------------------------- clic
    def clic(self, objetivo: str, timeout: int = 5000) -> bool:
        """Clic por texto visible, y si no, por selector CSS."""
        try:
            el = self.page.get_by_text(objetivo, exact=False)
            if el.count():
                primero = el.first
                if primero.is_visible():
                    primero.click(timeout=timeout)
                    return True
        except Exception:
            pass
        try:
            el = self.page.locator(objetivo)
            if el.count():
                primero = el.first
                if primero.is_visible():
                    primero.click(timeout=timeout)
                    return True
        except Exception:
            pass
        return False

    def clic_indice(self, selector: str, indice: int = 0,
                    timeout: int = 5000) -> bool:
        """Clic en el enésimo elemento que coincide con el selector."""
        try:
            el = self.page.locator(selector)
            if el.count() > indice:
                el.nth(indice).click(timeout=timeout)
                return True
        except Exception:
            pass
        return False

    # ---------------------------------------------------------- escribir
    def escribir(self, selector: str, texto: str,
                 timeout: int = 5000) -> bool:
        try:
            el = self.page.locator(selector).first
            el.wait_for(state="visible", timeout=timeout)
            el.fill("")
            el.type(texto, delay=40)
            return True
        except Exception:
            return False

    def enter(self) -> bool:
        try:
            self.page.keyboard.press("Enter")
            return True
        except Exception:
            return False

    # ------------------------------------------------------------ scroll
    def scroll(self, veces: int = 3, pausa: float = 0.8) -> int:
        """Baja la página para que carguen las imágenes perezosas."""
        hechos = 0
        for _ in range(max(0, veces)):
            try:
                self.page.mouse.wheel(0, 1400)
                time.sleep(pausa)
                hechos += 1
            except Exception:
                break
        return hechos

    def scroll_hasta(self, selector: str, intentos: int = 8) -> bool:
        """Baja hasta que aparezca un elemento."""
        for _ in range(intentos):
            try:
                if self.page.locator(selector).count():
                    return True
            except Exception:
                pass
            self.scroll(1)
        return False

    # ------------------------------------------------------------- mouse
    def mover(self, x: int, y: int) -> bool:
        try:
            self.page.mouse.move(x, y)
            return True
        except Exception:
            return False

    def arrastrar(self, origen: str, destino: str) -> bool:
        try:
            self.page.locator(origen).first.drag_to(
                self.page.locator(destino).first)
            return True
        except Exception:
            return False

    def esperar(self, segundos: float = 1.0) -> None:
        time.sleep(segundos)

    # ------------------------------------------------------------ popups
    def cerrar_popups(self) -> list[str]:
        """Cierra avisos de cookies y modales. Devuelve los que cerró."""
        cerrados: list[str] = []
        for texto in POPUPS:
            try:
                boton = self.page.get_by_role("button", name=texto, exact=False)
                if boton.count() and boton.first.is_visible():
                    boton.first.click(timeout=2500)
                    cerrados.append(texto)
                    time.sleep(0.4)
            except Exception:
                continue
        return cerrados


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="Manos y mouse sobre una página")
    ap.add_argument("--url", required=True)
    ap.add_argument("--scroll", type=int, default=0)
    ap.add_argument("--cerrar-popups", action="store_true")
    ap.add_argument("--clic")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--perfil", default="auto")
    args = ap.parse_args()

    import google

    with google.Google(perfil=args.perfil, visible=args.visible) as g:
        g._abrir()
        page = g._page
        page.goto(args.url, wait_until="domcontentloaded", timeout=45000)
        manos = Manos(page)

        if args.cerrar_popups:
            print("cerrados:", manos.cerrar_popups() or "ninguno")
        if args.scroll:
            print("scroll:", manos.scroll(args.scroll), "veces")
        if args.clic:
            print("clic:", args.clic, "->", manos.clic(args.clic))
        print("URL final:", page.url[:100])
        print("imágenes en la página:", page.locator("img").count())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
