"""Ojos del bot: lee números de parte dentro de las imágenes.

Por qué existe: en Google y en las casas de repuesto, la mayoría de los números
no están en el texto de la página, están en la FOTO de la etiqueta, la caja o
la pieza. Un bot que solo lee HTML se pierde esos números.

Cómo ve:
  * OCR nativo de Windows (Windows.Media.Ocr) vía winrt. No hace falta
    tesseract ni descargar modelos. El perfil del usuario está en es-VE y no
    tiene paquete OCR, así que se usa en-US, que reconoce igual los números de
    parte porque son ASCII.
  * Se mejora la imagen antes de leer: se agranda si es pequeña, se pasa a
    escala de grises y se sube el contraste. Las fotos de etiquetas suelen
    venir borrosas o en ángulo.

Qué devuelve: números candidatos con el texto donde aparecieron y la imagen de
la que salieron, para poder verificarlos a ojo.

Uso:
    python ojos.py --carpeta "C:/ruta/fotos"
    python ojos.py --pagina https://autopartsjr.com.ve/...
    python ojos.py --imagen foto.jpg
"""

from __future__ import annotations

import argparse
import asyncio
import io
import re
import sys
import tempfile
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import web as capa_web
import webpartes as W

EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}


@dataclass
class Lectura:
    numero: str
    contexto: str
    origen: str          # ruta o URL de la imagen
    texto_ocr: str = ""

    def fila(self) -> dict:
        return {"numero": self.numero, "contexto": self.contexto,
                "origen": self.origen}


# --------------------------------------------------------------------------- OCR
_MOTOR_OCR: str | None = None


def motor_ocr() -> str:
    """Qué motor OCR hay disponible: «winrt» o «tesseract».

    En Windows se usa el OCR nativo (Windows.Media.Ocr). En Linux, que es donde
    corre la nube, se usa tesseract, que se instala con el paquete del sistema.
    """
    global _MOTOR_OCR
    if _MOTOR_OCR is not None:
        return _MOTOR_OCR
    try:
        import winrt.windows.media.ocr  # noqa: F401
        _MOTOR_OCR = "winrt"
        return _MOTOR_OCR
    except Exception:
        pass
    import shutil
    _MOTOR_OCR = "tesseract" if shutil.which("tesseract") else ""
    return _MOTOR_OCR


def _motor_ocr():
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine

    motor = OcrEngine.try_create_from_user_profile_languages()
    if motor is None:
        motor = OcrEngine.try_create_from_language(Language("en-US"))
    if motor is None:
        raise RuntimeError("Windows no tiene motor OCR disponible.")
    return motor


def _variantes(datos: bytes):
    """Versiones de la imagen para probar el OCR.

    No siempre conviene preprocesar: en una etiqueta limpia el contraste alto
    cambia la H por un 1. Se prueban varias y se queda la que más números lee.
    """
    from PIL import Image, ImageEnhance, ImageOps

    base = Image.open(io.BytesIO(datos))
    if base.mode not in ("RGB", "L"):
        base = base.convert("RGB")
    yield base

    gris = ImageOps.grayscale(base)
    yield gris
    yield ImageEnhance.Contrast(gris).enhance(1.8)

    if max(base.size) < 900:
        factor = max(2, 900 // max(1, max(base.size)))
        grande = base.resize((base.width * factor, base.height * factor),
                             Image.LANCZOS)
        yield grande
        yield ImageEnhance.Contrast(ImageOps.grayscale(grande)).enhance(1.6)


def _ejecutar(coro):
    """Corre una corrutina aunque ya haya un event loop activo.

    Playwright mantiene su propio loop, y ahí `asyncio.run` falla con
    «coroutine was never awaited». En ese caso se corre en un hilo aparte.
    """
    try:
        return asyncio.run(coro)
    except RuntimeError:
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(asyncio.run, coro).result()


def ocr_bytes(datos: bytes) -> str:
    """Texto que se ve en la imagen, probando varias preparaciones."""
    mejor = ""
    mejor_puntaje = -1
    for img in _variantes(datos):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            ruta = tmp.name
        try:
            img.save(ruta, "PNG")
            texto = _ejecutar(_ocr_ruta(ruta))
        except Exception:
            continue
        finally:
            try:
                Path(ruta).unlink()
            except Exception:
                pass
        puntaje = len(numeros_de_texto(texto))
        if puntaje > mejor_puntaje:
            mejor, mejor_puntaje = texto, puntaje
        if puntaje >= 2:
            break
    return mejor


async def _ocr_ruta(ruta: str) -> str:
    if motor_ocr() == "tesseract":
        import subprocess

        salida = subprocess.run(
            ["tesseract", ruta, "stdout", "-l", "eng", "--psm", "11"],
            capture_output=True, text=True, timeout=60)
        return salida.stdout or ""

    from winrt.windows.storage import FileAccessMode, StorageFile
    from winrt.windows.graphics.imaging import BitmapDecoder

    archivo = await StorageFile.get_file_from_path_async(ruta)
    flujo = await archivo.open_async(FileAccessMode.READ)
    dec = await BitmapDecoder.create_async(flujo)
    bmp = await dec.get_software_bitmap_async()
    motor = _motor_ocr()
    res = await motor.recognize_async(bmp)
    return res.text or ""


def ocr_imagen(ruta: str | Path) -> str:
    return ocr_bytes(Path(ruta).read_bytes())


# ------------------------------------------------------------------ números
def numeros_de_texto(texto: str) -> list[tuple[str, str]]:
    """Números de parte dentro de un texto OCR, con su contexto."""
    if not texto:
        return []
    salida: list[tuple[str, str]] = []
    for num, ctx in capa_web.extraer_numeros(texto, limite=20):
        if W._es_ruido(num) or W.CONTEXTO_RUIDO.search(ctx):
            continue
        salida.append((num, ctx))
    return salida


def leer_imagen(datos: bytes, origen: str) -> list[Lectura]:
    try:
        texto = ocr_bytes(datos)
    except Exception:
        return []
    return [Lectura(numero=n, contexto=c, origen=origen, texto_ocr=texto)
            for n, c in numeros_de_texto(texto)]


def leer_archivo(ruta: str | Path) -> list[Lectura]:
    ruta = Path(ruta)
    try:
        datos = ruta.read_bytes()
    except Exception:
        return []
    return leer_imagen(datos, str(ruta))


def leer_carpeta(carpeta: str | Path, limite: int = 200) -> list[Lectura]:
    """Lee todas las imágenes de una carpeta (capturas, fotos del taller)."""
    carpeta = Path(carpeta)
    salida: list[Lectura] = []
    for i, f in enumerate(sorted(carpeta.rglob("*"))):
        if i >= limite:
            break
        if f.suffix.lower() in EXT and f.is_file():
            salida.extend(leer_archivo(f))
    return salida


# ------------------------------------------------------------------ páginas
def imagenes_de_pagina(url: str, limite: int = 8) -> list[str]:
    """URLs absolutas de las imágenes de una página de repuestos."""
    try:
        html = capa_web._pedir(url, timeout=20)
    except Exception:
        return []
    base = urllib.parse.urlsplit(url)
    raiz = f"{base.scheme}://{base.netloc}"
    salida: list[str] = []
    patrones = [
        r'<img[^>]+src="([^"]+)"',
        r'<img[^>]+data-src="([^"]+)"',
        r'<img[^>]+data-original="([^"]+)"',
        r'"image"\s*:\s*"([^"]+)"',
    ]
    for pat in patrones:
        for m in re.findall(pat, html, re.I):
            u = m.strip()
            if u.startswith("//"):
                u = base.scheme + ":" + u
            elif u.startswith("/"):
                u = raiz + u
            elif not u.startswith("http"):
                continue
            if u.lower().endswith((".svg", ".ico")):
                continue
            # Logos, íconos y banners no traen números de parte
            bajo = u.lower()
            if any(x in bajo for x in ("logo", "icon", "sprite", "banner",
                                       "favicon", "avatar", "flag")):
                continue
            if u not in salida:
                salida.append(u)
            if len(salida) >= limite:
                return salida
    return salida


def leer_pagina(url: str, limite: int = 6) -> list[Lectura]:
    """Abre una página y lee los números que aparecen en sus imágenes."""
    salida: list[Lectura] = []
    for img in imagenes_de_pagina(url, limite=limite):
        try:
            datos = capa_web._pedir_bytes(img, timeout=15)
        except Exception:
            continue
        if len(datos) < 2000:
            continue
        salida.extend(leer_imagen(datos, img))
    return salida


def leer_pagina_con_manos(url: str, limite: int = 8, scroll: int = 3,
                          visible: bool = False,
                          perfil: str | None = "auto") -> list[Lectura]:
    """Abre la página con el navegador, hace scroll y lee sus imágenes.

    Hace falta el navegador porque muchas fotos solo cargan al hacer scroll
    (lazy loading), y porque hay que cerrar el aviso de cookies primero.
    """
    import google
    import manos as _manos

    salida: list[Lectura] = []
    with google.Google(perfil=perfil, visible=visible) as g:
        g._abrir()
        page = g._page
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except Exception:
            return []
        m = _manos.Manos(page)
        m.cerrar_popups()
        m.scroll(scroll)
        try:
            srcs = page.eval_on_selector_all(
                "img", "els => els.map(e => e.currentSrc || e.src || '')")
        except Exception:
            srcs = []
        vistos: set[str] = set()
        for src in srcs:
            if not src or not src.startswith("http") or src in vistos:
                continue
            bajo = src.lower()
            if any(x in bajo for x in ("logo", "icon", "sprite", "banner",
                                       "favicon", "avatar", "flag")):
                continue
            if bajo.endswith((".svg", ".ico")):
                continue
            vistos.add(src)
            try:
                datos = capa_web._pedir_bytes(src, timeout=15)
            except Exception:
                continue
            if len(datos) < 2000:
                continue
            salida.extend(leer_imagen(datos, src))
            if len(vistos) >= limite:
                break
    return salida


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="Lee números de parte en imágenes")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--imagen")
    g.add_argument("--carpeta")
    g.add_argument("--pagina")
    ap.add_argument("--limite", type=int, default=8)
    ap.add_argument("--scroll", type=int, default=3,
                    help="bajar la página para que carguen las fotos")
    ap.add_argument("--visible", action="store_true")
    args = ap.parse_args()

    if args.imagen:
        lecturas = leer_archivo(args.imagen)
    elif args.carpeta:
        lecturas = leer_carpeta(args.carpeta, limite=args.limite)
    else:
        lecturas = leer_pagina_con_manos(args.pagina, limite=args.limite,
                                         scroll=args.scroll,
                                         visible=args.visible)

    if not lecturas:
        print("Sin números legibles.")
        return 1
    vistos: set[str] = set()
    for l in lecturas:
        if l.numero in vistos:
            continue
        vistos.add(l.numero)
        print(f"  {l.numero:22} {l.contexto[:44]:44} {l.origen[-40:]}")
    print(f"\n{len(vistos)} número(s) en {len(lecturas)} lectura(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
