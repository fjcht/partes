"""Matriz pieza × año: el mismo repuesto año por año, y hasta qué año llega.

La pregunta que responde: si busco «palier» en 2007, 2010 y 2015, ¿sale el
mismo número de parte? ¿Y hasta qué año se sigue usando?

Cómo lo hace:
  1. Para cada pieza y cada año, busca en Google y guarda los números que
     aparecen en ese año concreto.
  2. Compara: un número que sale en 2007, 2011 y 2015 sirve a todo el rango.
     Uno que solo sale en 2007 es de la primera generación.
  3. Deduce el rango real de cada número (primer y último año en que apareció)
     y lo contrasta con el rango del modelo en Venezuela.

Salida: Excel con tres hojas.
  Matriz          pieza | año | números encontrados
  Rango por numero pieza | número | desde | hasta | años | sitios
  Resumen         pieza | años con número | números distintos | estable

Uso:
    python matriz.py --marca CHERY --modelo X1 --sistema palieres --desde 2007 --hasta 2015 --paso 4
    python matriz.py --marca CHERY --modelo X1 --sistema "tren motriz" --paso 5 --excel salida.xlsx
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.parse
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import cobertura
import web as capa_web
import webpartes as W


@dataclass
class Hallazgo:
    pieza: str
    anio: int
    numero: str
    sitio: str
    url: str
    contexto: str = ""


@dataclass
class Rango:
    pieza: str
    numero: str
    anios: list[int] = field(default_factory=list)
    sitios: set[str] = field(default_factory=set)
    url: str = ""

    @property
    def desde(self) -> int:
        return min(self.anios) if self.anios else 0

    @property
    def hasta(self) -> int:
        return max(self.anios) if self.anios else 0

    @property
    def estable(self) -> bool:
        return len(self.anios) >= 2


SINONIMOS = {
    "tripoide": ("tripoide", "tripode", "triceta", "palier", "homocinetica",
                 "cv joint", "cv axle", "half shaft", "driveshaft"),
    "tripode": ("tripoide", "tripode", "triceta", "palier", "homocinetica",
                "cv joint", "cv axle", "half shaft", "driveshaft"),
    "cv axle": ("tripoide", "tripode", "triceta", "palier", "homocinetica",
                "cv joint", "cv axle", "half shaft", "driveshaft"),
    "palier": ("tripoide", "tripode", "triceta", "palier", "homocinetica",
               "cv joint", "cv axle", "half shaft", "driveshaft"),
}


PALABRAS_URL = ("TRIPOIDE", "TRIPODE", "PALIER", "CHERY", "HOMOCINETICA",
                "PRODUCT", "SHOP", "CATEGORIA", "REPUESTO", "PUNTA")


def _numeros_de_url(url: str) -> list[tuple[str, str]]:
    """Números de parte que van dentro de la URL del producto.

    El slug trae el número pegado a palabras: s12-2203010ad-tripoide-chery-x1.
    Se corta en la primera palabra conocida para quedarse con el número limpio.
    """
    texto = urllib.parse.unquote(url).upper()
    salida: list[tuple[str, str]] = []
    for num, ctx in capa_web.extraer_numeros(texto, limite=6):
        limpio = num
        for palabra in PALABRAS_URL:
            corte = limpio.find("-" + palabra)
            if corte > 0:
                limpio = limpio[:corte]
        limpio = limpio.strip("-")
        if not limpio:
            continue
        # El slug también trae años y modelos: X1-2011-2015, ARAUCA-2006-2012.
        # Eso no es un número de parte.
        if re.search(r"(?:^|-)(19|20)\d{2}(?:-|$)", limpio):
            continue
        if any(p in limpio for p in ("ARAUCA", "QQ6", "QQ3", "TIGGO", "COWIN",
                                     "ORINOCO", "SINCRONICO", "CON-ABS",
                                     "EXT", "INT", "16V", "8V")):
            continue
        salida.append((limpio, ctx))
    return salida


def _menciona_pieza(texto: str, pieza: str) -> bool:
    """True si el texto habla de la pieza buscada o de un sinónimo suyo."""
    bajo = W._sin_acentos(texto)
    for palabra in SINONIMOS.get(pieza, (pieza,)):
        if W._sin_acentos(palabra) in bajo:
            return True
    return False


def piezas_de(sistema: str) -> list[str]:
    norm = W.normalizar_sistema(sistema) or sistema.strip().lower()
    if norm in W.GRUPOS:
        salida: list[str] = []
        for sub in W.GRUPOS[norm]:
            for p in W.SISTEMA_PIEZAS.get(sub, []):
                if p not in salida:
                    salida.append(p)
        return salida
    return W.SISTEMA_PIEZAS.get(norm) or [norm]


def barrer(marca: str, modelo: str | None, sistema: str,
           anios: list[int], paginas: int = 1, pausa: float = 0.3,
           motor: str = "google", perfil: str | None = "auto",
           visible: bool = False, progreso=None,
           profundidad: int = 3, ojos: bool = False,
           espera: int = 180) -> list[Hallazgo]:
    """Busca cada pieza en cada año y devuelve los hallazgos con su año.

    `profundidad` es cuántas URLs de resultado se abren por consulta. Abrir las
    8 multiplicaba el tiempo sin aportar números: el título y el texto del
    resultado ya traen el número en la mayoría de los listados.
    """
    piezas = piezas_de(sistema)
    cache = W._cache_cargar()
    hallazgos: list[Hallazgo] = []
    vistos: set[tuple[str, int, str]] = set()

    for pieza in piezas:
        for anio in anios:
            urls_pieza = 0
            for consulta in W._consultas_barrido(marca, modelo, anio, pieza):
                resultados = W._buscar_cacheado(consulta, cache, motor=motor,
                                                perfil=perfil, visible=visible,
                                                espera=espera)
                for r in resultados:
                    urls_pieza += 1
                    if progreso:
                        progreso(pieza, anio, r["url"])
                    candidatos = capa_web.extraer_numeros(
                        f"{r['titulo']} {r.get('snippet') or r.get('texto') or ''}",
                        limite=10)
                    # El número suele estar en la propia URL del producto:
                    # daweimotors.com/shop/s12-2203010ad-tripoide
                    candidatos += _numeros_de_url(r["url"])
                    if urls_pieza <= profundidad:
                        try:
                            cuerpo = capa_web._texto_plano(
                                capa_web._pedir(r["url"], timeout=8))
                            candidatos += capa_web.extraer_numeros(cuerpo, limite=12)
                        except Exception:
                            pass
                    if ojos and urls_pieza <= profundidad:
                        try:
                            import ojos as _ojos
                            for lec in _ojos.leer_pagina(r["url"], limite=4):
                                candidatos.append((lec.numero, lec.texto_ocr[:200]))
                        except Exception:
                            pass
                    for num, ctx in candidatos:
                        if W._es_ruido(num) or W.CONTEXTO_RUIDO.search(ctx):
                            continue
                        texto = f"{r['titulo']} {ctx}"
                        bajo = W._sin_acentos(texto)
                        con_marca = (W._sin_acentos(marca) in bajo
                                     or bool(W._modelos(texto, marca)))
                        if not con_marca:
                            continue
                        # La página tiene que hablar de la pieza buscada: si no,
                        # el número es de otro repuesto (un separador, un filtro).
                        if not _menciona_pieza(texto, pieza):
                            continue
                        clave = (pieza, anio, num)
                        if clave in vistos:
                            continue
                        vistos.add(clave)
                        hallazgos.append(Hallazgo(
                            pieza=pieza, anio=anio, numero=num,
                            sitio=capa_web._fuente(r["url"]),
                            url=r["url"], contexto=ctx[:160]))
                    if urls_pieza >= paginas * 8:
                        break
                time.sleep(pausa)
                if urls_pieza >= paginas * 8:
                    break
        # Guardar por pieza: si se corta, no se pierde lo ya buscado
        W._cache_guardar(cache)

    W._cache_guardar(cache)
    return hallazgos


def rangos(hallazgos: list[Hallazgo]) -> list[Rango]:
    """Agrupa por pieza y número, y junta los años en que apareció."""
    mapa: dict[tuple[str, str], Rango] = {}
    for h in hallazgos:
        clave = (h.pieza, h.numero)
        r = mapa.get(clave)
        if r is None:
            r = mapa[clave] = Rango(pieza=h.pieza, numero=h.numero, url=h.url)
        if h.anio not in r.anios:
            r.anios.append(h.anio)
        r.sitios.add(h.sitio)
    salida = list(mapa.values())
    for r in salida:
        r.anios.sort()
    salida.sort(key=lambda r: (r.pieza, -len(r.anios), r.numero))
    return salida


def exportar(hallazgos: list[Hallazgo], rs: list[Rango], destino: Path | str,
             marca: str, modelo: str | None, sistema: str,
             anios: list[int]) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    verde = PatternFill("solid", fgColor="C7FF35")
    gris = PatternFill("solid", fgColor="E8EAEC")

    def cabecera(ws, titulos, anchos):
        ws.append(titulos)
        for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
            c = ws.cell(row=1, column=i)
            c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
            c.fill = verde
            c.alignment = Alignment(vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = a
        ws.freeze_panes = "A2"

    # --- Matriz: pieza | año | números
    ws = wb.active
    ws.title = "Matriz"
    cabecera(ws, ["Pieza", "Año", "Números encontrados", "Cuántos"],
             [30, 8, 70, 9])
    por_pieza_anio: dict[tuple[str, int], list[str]] = defaultdict(list)
    for h in hallazgos:
        if h.numero not in por_pieza_anio[(h.pieza, h.anio)]:
            por_pieza_anio[(h.pieza, h.anio)].append(h.numero)
    for pieza in sorted({h.pieza for h in hallazgos}):
        for anio in anios:
            nums = por_pieza_anio.get((pieza, anio), [])
            ws.append([pieza, anio, ", ".join(nums), len(nums)])
            if not nums:
                ws.cell(row=ws.max_row, column=3).fill = gris

    # --- Rango por número
    ws2 = wb.create_sheet("Rango por numero")
    cabecera(ws2, ["Pieza", "Número", "Desde", "Hasta", "Años", "Sitios",
                   "Estable", "URL"],
             [30, 24, 8, 8, 22, 8, 9, 55])
    for r in rs:
        ws2.append([r.pieza, r.numero, r.desde, r.hasta,
                    ", ".join(str(a) for a in r.anios), len(r.sitios),
                    "sí" if r.estable else "no", r.url])

    # --- Resumen por pieza
    ws3 = wb.create_sheet("Resumen")
    cabecera(ws3, ["Pieza", "Años con número", "Años barridos",
                   "Números distintos", "Estables", "Conclusión"],
             [30, 16, 14, 17, 10, 60])
    for pieza in sorted({h.pieza for h in hallazgos}):
        propios = [r for r in rs if r.pieza == pieza]
        con_num = len({h.anio for h in hallazgos if h.pieza == pieza})
        estables = [r for r in propios if r.estable]
        if not propios:
            conclusion = "Sin números en ningún año."
        elif estables:
            mejor = max(estables, key=lambda r: len(r.anios))
            conclusion = (f"{mejor.numero} aparece en {len(mejor.anios)} años "
                          f"({mejor.desde}-{mejor.hasta}): mismo número en todo el rango.")
        else:
            conclusion = ("Cada año trae un número distinto: no hay número "
                          "común verificado, hay que confirmar por motor.")
        ws3.append([pieza, con_num, len(anios), len(propios), len(estables),
                    conclusion])

    # --- Ficha
    ws4 = wb.create_sheet("Ficha")
    ws4.append(["Dato", "Valor"])
    for c in ws4[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = verde
    ws4.column_dimensions["A"].width = 26
    ws4.column_dimensions["B"].width = 62
    ficha = cobertura.ficha(marca, modelo)
    for k, v in [("Marca", marca), ("Modelo", modelo or "todos"),
                 ("Sistema", sistema),
                 ("Años barridos", f"{anios[0]}-{anios[-1]} ({len(anios)})"),
                 ("Años del modelo en Venezuela",
                  f"{ficha.get('desde')}-{ficha.get('hasta')}"
                  if ficha.get("conocido") else ficha.get("nota", "")),
                 ("Piezas", len({h.pieza for h in hallazgos})),
                 ("Números distintos", len({h.numero for h in hallazgos})),
                 ("Números estables", sum(1 for r in rs if r.estable))]:
        ws4.append([k, v])

    wb.save(destino)
    return destino


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        description="Matriz pieza × año: mismo número o no, y hasta qué año")
    ap.add_argument("--marca", required=True)
    ap.add_argument("--modelo")
    ap.add_argument("--sistema", required=True)
    ap.add_argument("--desde", type=int)
    ap.add_argument("--hasta", type=int)
    ap.add_argument("--paso", type=int, default=4)
    ap.add_argument("--paginas", type=int, default=1)
    ap.add_argument("--profundidad", type=int, default=3,
                    help="cuántas URLs de resultado abrir por consulta")
    ap.add_argument("--motor", choices=["google", "ddg"], default="google")
    ap.add_argument("--perfil", default="auto")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--espera", type=int, default=180,
                    help="segundos que la ventana espera a que resuelvas el captcha")
    ap.add_argument("--ojos", action="store_true",
                    help="leer también los números dentro de las imágenes (OCR)")
    ap.add_argument("--excel")
    args = ap.parse_args()

    if args.desde or args.hasta:
        desde = args.desde or 2005
        hasta = args.hasta or 2024
        anios = list(range(desde, hasta + 1, max(1, args.paso)))
        if anios and anios[-1] != hasta:
            anios.append(hasta)
    else:
        anios = cobertura.anios(args.marca, args.modelo, paso=max(1, args.paso))

    if not anios:
        print(f"Sin rango de años para {args.marca} {args.modelo or ''}. "
              f"Usa --desde y --hasta.")
        return 1

    ficha = cobertura.ficha(args.marca, args.modelo)
    print(f"\n{args.marca} {args.modelo or ''} · {args.sistema}")
    if ficha.get("conocido"):
        print(f"  años en Venezuela: {ficha['desde']}-{ficha['hasta']}")
    print(f"  barrido: {anios[0]}-{anios[-1]} ({len(anios)} años: "
          f"{', '.join(str(a) for a in anios)})\n")

    def progreso(pieza, anio, url):
        print(f"  {pieza[:26]:26} {anio}  {url[:58]}", flush=True)

    try:
        hallazgos = barrer(args.marca, args.modelo, args.sistema, anios,
                           paginas=args.paginas, motor=args.motor,
                           perfil=args.perfil, visible=args.visible,
                           progreso=progreso, profundidad=args.profundidad,
                           ojos=args.ojos, espera=args.espera)
    except Exception as exc:
        if type(exc).__name__ == "Captcha":
            print(f"\n[detenido] {exc}")
            print("Resuelve el captcha una vez y vuelve a correr:")
            print(f"  python matriz.py --marca {args.marca} "
                  f"--sistema {args.sistema} --visible")
            return 2
        if type(exc).__name__ == "PerfilOcupado":
            print(f"\n[detenido] {exc}")
            return 3
        raise
    rs = rangos(hallazgos)

    if not hallazgos:
        print("\nSin números en ningún año.")
        return 1

    print(f"\n{len(hallazgos)} hallazgo(s), {len(rs)} número(s)\n")
    for r in rs:
        marca_est = "ESTABLE" if r.estable else "un año"
        print(f"  {r.pieza[:24]:24} {r.numero:20} {r.desde}-{r.hasta}  "
              f"{marca_est:8} {', '.join(str(a) for a in r.anios)}")

    if args.excel:
        destino = exportar(hallazgos, rs, args.excel, args.marca, args.modelo,
                           args.sistema, anios)
        print(f"\nExcel: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
