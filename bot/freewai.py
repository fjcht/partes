"""Catálogo de Freewai: número de parte + motores + modelos, sin captcha.

Por qué Freewai y no Google: Freewai es un exportador chino con el catálogo
organizado POR CÓDIGO DE MOTOR (SQR371, SQR372, SQR472, SQR473, SQR481,
SQRE4T15...). Cada ficha trae en el título el número de parte y los motores y
modelos a los que sirve:

    timing belt tensioner (tension pulley) 473H-1007060 for SQR473 SQR481
    SQR484 engine on Chery A1 J1 A3 J3 A5 QQ6 Tiggo J11 V5 Eastar
    [Chery A1 J1, A3 J3, A5, QQ6, X1, Tiggo J11, V5;
     Acteco engine SQR473 1.3L, SQR481 1.6L 1.8L, SQR484 2.0L]

Eso es justo lo que el taller necesita, y no hay captcha ni bloqueo por IP.

Uso:
    python freewai.py --motor SQR473
    python freewai.py --motor SQR473 --motor SQR481 --excel salida.xlsx
    python freewai.py --todos --excel catalogo_freewai.xlsx
    python freewai.py --buscar tripoide
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import web as capa_web

BASE = "https://www.freewai.com"

# Categorías por motor que publica Freewai (descubiertas en la portada)
MOTORES = {
    "SQR371": "https://www.freewai.com/chery-engine-sqr371-c-69_187_422_251.html",
    "SQR372": "https://www.freewai.com/chery-engine-sqr372-c-69_187_422_424.html",
    "SQR472": "https://www.freewai.com/chery-engine-sqr472-c-69_187_422_425.html",
    "SQR473": "https://www.freewai.com/chery-engine-sqr473-c-69_187_422_252.html",
    "SQR475": "https://www.freewai.com/chery-engine-sqr475-c-69_187_422_255.html",
    "SQR477": "https://www.freewai.com/chery-engine-sqr477-c-69_187_422_253.html",
    "SQR480": "https://www.freewai.com/chery-engine-sqr480-c-69_187_422_216.html",
    "SQR481": "https://www.freewai.com/chery-engine-sqr481-c-69_187_422_423.html",
    "SQR484": "https://www.freewai.com/chery-engine-sqr484-c-69_187_422_247.html",
    "E4G16": "https://www.freewai.com/chery-engine-e4g16-c-69_187_422_254.html",
    "SQRE4T15": "https://www.freewai.com/chery-engine-sqre4t15-c-69_187_422_258.html",
    "F4J15": "https://www.freewai.com/chery-engine-f4j15-c-69_187_422_228.html",
    "F4J20": "https://www.freewai.com/chery-engine-f4j20-c-69_187_422_227.html",
    "F4J16": "https://www.freewai.com/chery-engine-f4j16-c-69_187_422_215.html",
}

# Categorías de otros sistemas, para cuando no se busca por motor
OTRAS = {
    "frenos": "https://www.freewai.com/brake-pad-shoe-china-brand-c-289_363.html",
    "control-electronico": "https://www.freewai.com/electronic-control-chery-c-358_400.html",
}

PATRON_PRODUCTO = re.compile(
    r'href="(https://www\.freewai\.com/[^"]+-p-\d+\.html)"')
PATRON_MOTOR = re.compile(r"\b(SQR\d{3}[A-Z]?|E4G16|SQRE4T15|F4J\d{2})\b")
PATRON_NUMERO = re.compile(
    r"\b(?=[A-Z0-9\-]{6,24}\b)(?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{4,22}[A-Z0-9]\b")
PATRON_MODELO = re.compile(
    r"\b(A1|J1|A3|J3|A5|E5|QQ3|QQ6|QQ|M1|X1|Cowin|Fulwin|Tiggo|J11|V5|Eastar|"
    r"Arauca|Orinoco|Arrizo\s?\d|Tiggo\s?\d(?:\s?Pro)?|Omoda\s?5)\b", re.I)

RUIDO = {"SQR371", "SQR372", "SQR472", "SQR473", "SQR475", "SQR477",
         "SQR480", "SQR481", "SQR484", "E4G16", "SQRE4T15", "F4J15",
         "F4J20", "F4J16", "CHERY", "FREEWAI", "HTML", "HTTPS", "HTTP"}


@dataclass
class Producto:
    numero: str = ""
    nombre: str = ""
    motores: list[str] = field(default_factory=list)
    modelos: list[str] = field(default_factory=list)
    categoria: str = ""
    url: str = ""
    cilindrada: str = ""

    def fila(self) -> dict:
        return {
            "numero": self.numero,
            "nombre": self.nombre,
            "motores": ", ".join(self.motores),
            "modelos": ", ".join(self.modelos),
            "cilindrada": self.cilindrada,
            "categoria": self.categoria,
            "url": self.url,
        }


def _limpiar_numero(num: str) -> str:
    """Quita el sufijo de motor pegado al número: 473H1007060SQR473."""
    limpio = num.strip("-")
    for motor in MOTORES:
        if limpio.upper().endswith(motor):
            limpio = limpio[: -len(motor)]
    return limpio.strip("-")


def _numero_de_slug(url: str) -> str:
    """El número va en el slug: ...-473h1007060-for-sqr473-..."""
    slug = url.rsplit("/", 1)[-1].lower()
    m = re.search(r"-(\d{3}[a-z]?\d{6,}[a-z]?)-", slug)
    if m:
        return m.group(1).upper()
    return ""


def _nombre_de_slug(url: str) -> str:
    slug = url.rsplit("/", 1)[-1].lower()
    slug = re.sub(r"-p-\d+\.html$", "", slug)
    corte = re.search(r"-(?:\d{3}[a-z]?\d{6,}|for|on)-", slug)
    if corte:
        slug = slug[: corte.start()]
    return slug.replace("-", " ").strip().capitalize()


def leer_producto(url: str) -> Producto | None:
    """Lee una ficha de producto de Freewai."""
    try:
        html = capa_web._pedir(url, timeout=25)
    except Exception:
        return None
    texto = capa_web._texto_plano(html)
    titulo = texto[:400]

    p = Producto(url=url)
    p.numero = _numero_de_slug(url)
    p.nombre = _nombre_de_slug(url)

    # Motores y modelos del título de la ficha
    p.motores = sorted({m.upper() for m in PATRON_MOTOR.findall(titulo)})
    p.modelos = sorted({m.strip() for m in PATRON_MODELO.findall(titulo)})

    # Cilindrada: «SQR473 1.3L»
    cil = re.search(r"(SQR\d{3}[A-Z]?)\s+(\d\.\d)L", titulo)
    if cil:
        p.cilindrada = f"{cil.group(1)} {cil.group(2)}L"

    # Si el slug no trajo número, se busca en el texto
    if not p.numero:
        for num, _ in capa_web.extraer_numeros(titulo, limite=8):
            limpio = _limpiar_numero(num)
            if limpio and limpio.upper() not in RUIDO:
                p.numero = limpio
                break
    return p if p.numero else None


CACHE = Path(__file__).resolve().parent / "datos" / "freewai_cache.json"


def _cache_cargar() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _cache_guardar(cache: dict) -> None:
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _de_dict(d: dict) -> Producto:
    return Producto(
        numero=d.get("numero", ""), nombre=d.get("nombre", ""),
        motores=[m.strip() for m in (d.get("motores") or "").split(",") if m.strip()],
        modelos=[m.strip() for m in (d.get("modelos") or "").split(",") if m.strip()],
        cilindrada=d.get("cilindrada", ""), categoria=d.get("categoria", ""),
        url=d.get("url", ""))


def productos_de_categoria(url: str, categoria: str = "",
                           pausa: float = 0.3,
                           progreso=None) -> list[Producto]:
    """Todos los productos de una categoría, con caché en disco.

    Sin caché, cada corrida vuelve a pedir las 14 categorías y Freewai acaba
    limitando: devolvía 0 productos y la lista salía sin números.
    """
    cache = _cache_cargar()
    if categoria in cache:
        return [_de_dict(d) for d in cache[categoria]]

    try:
        html = capa_web._pedir(url, timeout=30)
    except Exception:
        return []
    enlaces = list(dict.fromkeys(PATRON_PRODUCTO.findall(html)))
    salida: list[Producto] = []
    for i, enlace in enumerate(enlaces, 1):
        if progreso:
            progreso(categoria, i, len(enlaces), enlace)
        p = leer_producto(enlace)
        if p:
            p.categoria = categoria
            salida.append(p)
        time.sleep(pausa)
    if salida:
        cache[categoria] = [p.fila() for p in salida]
        _cache_guardar(cache)
    return salida


def buscar(consulta: str, paginas: int = 1) -> list[Producto]:
    """Búsqueda por palabra en Freewai."""
    import urllib.parse

    salida: list[Producto] = []
    for pagina in range(1, paginas + 1):
        url = (f"{BASE}/advanced_search_result.html?"
               + urllib.parse.urlencode({"keyword": consulta, "page": pagina}))
        try:
            html = capa_web._pedir(url, timeout=30)
        except Exception:
            break
        enlaces = list(dict.fromkeys(PATRON_PRODUCTO.findall(html)))
        if not enlaces:
            break
        for enlace in enlaces:
            p = leer_producto(enlace)
            if p:
                p.categoria = f"busqueda:{consulta}"
                salida.append(p)
            time.sleep(0.3)
    return salida


def exportar(items: list[Producto], destino: Path | str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Productos"

    titulos = ["Número de parte", "Nombre", "Motores", "Modelos",
               "Cilindrada", "Categoría", "URL"]
    anchos = [24, 46, 26, 40, 16, 22, 60]
    ws.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"

    for p in items:
        f = p.fila()
        ws.append([f["numero"], f["nombre"], f["motores"], f["modelos"],
                   f["cilindrada"], f["categoria"], f["url"]])

    # Hoja por motor: qué números sirven a cada motor
    ws2 = wb.create_sheet("Por motor")
    ws2.append(["Motor", "Números", "Cuántos"])
    for c in ws2[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    ws2.column_dimensions["A"].width = 14
    ws2.column_dimensions["B"].width = 90
    ws2.column_dimensions["C"].width = 10
    por_motor: dict[str, list[str]] = {}
    for p in items:
        for m in p.motores:
            por_motor.setdefault(m, []).append(p.numero)
    for motor in sorted(por_motor):
        nums = sorted(set(por_motor[motor]))
        ws2.append([motor, ", ".join(nums), len(nums)])

    wb.save(destino)
    return destino


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        description="Catálogo Freewai: número de parte, motores y modelos")
    ap.add_argument("--motor", action="append", default=[],
                    help="código de motor (SQR473). Se puede repetir")
    ap.add_argument("--todos", action="store_true",
                    help="recorrer todas las categorías por motor")
    ap.add_argument("--buscar", help="buscar por palabra")
    ap.add_argument("--excel")
    args = ap.parse_args()

    def progreso(cat, i, total, url):
        print(f"  [{i:3}/{total}] {cat:12} {url[-58:]}", flush=True)

    items: list[Producto] = []
    if args.buscar:
        print(f"\nBuscando «{args.buscar}» en Freewai\n")
        items = buscar(args.buscar)
    else:
        motores = list(MOTORES) if args.todos else [m.upper() for m in args.motor]
        if not motores:
            print("Indica --motor SQR473, --todos o --buscar PALABRA")
            return 1
        for motor in motores:
            url = MOTORES.get(motor)
            if not url:
                print(f"  motor desconocido: {motor}")
                continue
            print(f"\n{motor}\n")
            items.extend(productos_de_categoria(url, motor, progreso=progreso))

    if not items:
        print("\nSin productos.")
        return 1

    print(f"\n{len(items)} producto(s)\n")
    ancho = max(len(p.numero) for p in items)
    for p in items[:40]:
        print(f"  {p.numero:<{ancho}}  {p.nombre[:34]:34} "
              f"{', '.join(p.motores)[:22]:22} {', '.join(p.modelos)[:30]}")

    if args.excel:
        destino = exportar(items, args.excel)
        print(f"\nExcel: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
