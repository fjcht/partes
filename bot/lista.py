"""Libro Excel de trabajo: lista maestra, cruce de números y cotización.

Genera un .xlsx con cuatro hojas pensadas para comprar y vender rápido:

  Lista       una fila por marca + modelo + número de parte
  Cruce       un número por fila con los modelos donde sirve y cuántos son
  Cotización  números sin precio en CassChoice, listos para pedir cotización
  Resumen     conteos y cobertura

Acepta una marca o una lista de marcas (para el libro completo de marcas chinas).
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from nucleo import PartsBot

VERDE = "C7FF35"
GRAFITO = "171C20"


def _cabecera(hoja, titulos: list[str], anchos: list[int]) -> None:
    hoja.append(titulos)
    for i, (titulo, ancho) in enumerate(zip(titulos, anchos), start=1):
        c = hoja.cell(row=1, column=i)
        c.font = Font(bold=True, color=GRAFITO, name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor=VERDE)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        hoja.column_dimensions[get_column_letter(i)].width = ancho
    hoja.freeze_panes = "A2"
    hoja.row_dimensions[1].height = 28


def exportar_libro(bot: PartsBot, marca, modelo: str | None = None,
                   sistema: str | None = None, anio: int | None = None,
                   incluir_web: bool = False, destino: Path | str | None = None,
                   enriquecer: int = 0, verificar: bool = False) -> Path:
    marcas = [marca] if isinstance(marca, str) else list(marca)
    etiqueta = marcas[0] if len(marcas) == 1 else "Marcas_chinas"

    destino = Path(destino) if destino else Path(f"Lista_{etiqueta}.xlsx".replace(" ", "_"))
    destino.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    h = wb.active
    h.title = "Lista"
    _cabecera(h, ["Marca", "Modelo", "Año desde", "Año hasta", "Número de parte",
                  "Nombre de la pieza", "Sistema", "FOB USD", "Venta USD", "Stock",
                  "Cruza en (nº modelos)", "Modelos donde sirve", "Reemplazos",
                  "Marcas del repuesto", "Origen", "URL"],
              [12, 34, 10, 10, 22, 42, 14, 10, 11, 8, 12, 46, 24, 22, 18, 40])

    c = wb.create_sheet("Cruce")
    _cabecera(c, ["Marca", "Número de parte", "Nombre de la pieza", "Sistema",
                  "Nº modelos", "Modelos donde sirve", "Años", "FOB USD", "Origen"],
              [12, 22, 42, 14, 10, 60, 14, 10, 18])

    q = wb.create_sheet("Cotización")
    _cabecera(q, ["Marca", "Número de parte", "Nombre de la pieza", "Sistema", "Modelo",
                  "Cantidad", "Motivo", "Origen", "URL"],
              [12, 22, 42, 14, 22, 10, 34, 18, 40])

    total = con_precio = en_cass = de_web = numeros = 0

    for m in marcas:
        piezas = bot.buscar(m, modelo, sistema, anio, limite_vivo=enriquecer,
                            incluir_web=incluir_web)
        if not piezas:
            continue
        if verificar:
            bot._enriquecer(piezas)

        compat = bot.catalogo.compatibilidad_lote([p.numero for p in piezas])
        cruce: dict[str, list[dict]] = {}
        for p in piezas:
            cruce[p.numero] = [f for f in compat.get(p.numero.upper(), [])
                               if (f.get("marca") or "").upper() == m.upper()]

        por_numero: dict[str, dict] = {}
        for p in piezas:
            filas = cruce.get(p.numero, [])
            modelos = sorted({f["modelo"] for f in filas if f.get("modelo")})
            desde = min((f["desde"] for f in filas if f.get("desde")), default=None)
            hasta = max((f["hasta"] for f in filas if f.get("hasta")), default=None)
            fila = p.fila(bot.margen)
            total += 1
            if fila["fob_usd"] not in ("", None):
                con_precio += 1
            if p.en_vivo:
                en_cass += 1
            if p.origen.startswith("web"):
                de_web += 1

            h.append([
                m, modelo or ("; ".join(modelos) if modelos else "todos"),
                desde or "", hasta or "",
                p.numero, p.descripcion, p.sistema,
                fila["fob_usd"], fila["venta_usd"], fila["stock"],
                len(modelos), "; ".join(modelos), fila["reemplazos"],
                fila["marcas"], p.origen, p.url,
            ])

            item = por_numero.setdefault(p.numero, {
                "descripcion": p.descripcion, "sistema": p.sistema,
                "modelos": set(), "desde": None, "hasta": None,
                "fob": fila["fob_usd"], "origen": p.origen,
            })
            item["modelos"].update(modelos)
            if desde and (item["desde"] is None or desde < item["desde"]):
                item["desde"] = desde
            if hasta and (item["hasta"] is None or hasta > item["hasta"]):
                item["hasta"] = hasta

            if fila["fob_usd"] in ("", None):
                motivo = ("no está en CassChoice" if not p.en_vivo
                          else "está en CassChoice sin precio publicado")
                q.append([m, p.numero, p.descripcion, p.sistema, modelo or "todos",
                          1, motivo, p.origen, p.url])

        for numero, item in sorted(por_numero.items(), key=lambda kv: -len(kv[1]["modelos"])):
            c.append([
                m, numero, item["descripcion"], item["sistema"], len(item["modelos"]),
                "; ".join(sorted(item["modelos"])),
                f"{item['desde'] or ''}-{item['hasta'] or ''}".strip("-"),
                item["fob"], item["origen"],
            ])
        numeros += len(por_numero)

    r = wb.create_sheet("Resumen")
    _cabecera(r, ["Dato", "Valor"], [38, 26])
    r.append(["Marcas", ", ".join(marcas) if len(marcas) <= 6 else f"{len(marcas)} marcas"])
    r.append(["Modelo", modelo or "todos"])
    r.append(["Sistema", sistema or "todos"])
    r.append(["Año", anio or "todos"])
    r.append(["Piezas en la lista", total])
    r.append(["Con precio", con_precio])
    r.append(["Sin precio (a cotizar)", total - con_precio])
    r.append(["Verificadas en CassChoice", en_cass])
    r.append(["Traídas de la web", de_web])
    r.append(["Números distintos", numeros])
    r.append(["Margen aplicado", f"{bot.margen * 100:.0f} %"])

    wb.save(destino)
    return destino
