"""Ficha de partes: marca + año + modelo + sistema -> números verificados.

Responde a pedidos como «2011 chery tiggo partes distribucion» con números de
parte reales, su descripción y los tres precios con los que trabaja CassChoice
(OE original, OEM, AM aftermarket), más la evidencia de que sirven para ese
vehículo y año.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from cass import precio_usd
from sistemas import clasificar, claves, normalizar_sistema

# Cómo se llama cada sistema en el pedido del taller
NOMBRES = {
    "distribucion": "Distribución (correa/cadena)",
    "motor": "Motor",
    "frenos": "Frenos",
    "suspension": "Suspensión",
    "direccion": "Dirección",
    "transmision": "Transmisión",
    "diferencial": "Diferencial",
    "refrigeracion": "Refrigeración",
    "inyeccion": "Inyección",
    "electricidad": "Electricidad",
    "mantenimiento": "Mantenimiento",
    "carroceria": "Carrocería",
    "otros": "Otros",
}


@dataclass
class Item:
    numero: str
    descripcion: str
    sistema: str
    oe_marca: str = ""
    oe_usd: float | None = None
    oem_marca: str = ""
    oem_usd: float | None = None
    am_marca: str = ""
    am_usd: float | None = None
    en_casschoice: bool = False
    score: int = 0
    evidencia: str = "sin verificar"
    url: str = ""
    origen: str = "catalogo"
    modelos: list[str] = field(default_factory=list)
    anios: str = ""
    reemplazos: list[str] = field(default_factory=list)

    @property
    def verificado(self) -> bool:
        return self.en_casschoice and self.score >= 1

    def fila(self) -> dict:
        return {
            "numero": self.numero,
            "descripcion": self.descripcion,
            "sistema": self.sistema,
            "oe_marca": self.oe_marca,
            "oe_usd": self.oe_usd if self.oe_usd is not None else "",
            "oem_marca": self.oem_marca,
            "oem_usd": self.oem_usd if self.oem_usd is not None else "",
            "am_marca": self.am_marca,
            "am_usd": self.am_usd if self.am_usd is not None else "",
            "en_casschoice": "sí" if self.en_casschoice else "no",
            "verificado": "sí" if self.verificado else "no",
            "evidencia": self.evidencia,
            "modelos": "; ".join(self.modelos),
            "anios": self.anios,
            "reemplazos": ", ".join(self.reemplazos),
            "origen": self.origen,
            "url": self.url,
        }


def _precios_por_tipo(productos: list[dict]) -> dict:
    """Agrupa los productos de CassChoice en OE / OEM / AM."""
    salida = {"oe": ("", None), "oem": ("", None), "am": ("", None)}
    for p in productos:
        tipo = (p.get("brand_type") or "").upper()
        marca = p.get("brand_name") or ""
        precio = precio_usd(p)
        if tipo == "ORIGINAL":
            clave = "oe"
        elif tipo == "OEM":
            clave = "oem"
        elif tipo == "AFTERMARKET":
            clave = "am"
        else:
            continue
        marca_actual, precio_actual = salida[clave]
        if precio is not None and (precio_actual is None or precio < precio_actual):
            salida[clave] = (marca, precio)
        elif precio is None and not marca_actual:
            salida[clave] = (marca, None)
    return salida


def construir(bot, marca: str, anio: int | None, modelo: str | None,
              sistema: str, incluir_web: bool = True, max_verificar: int = 25,
              pausa: float = 0.3) -> list[Item]:
    """Arma la ficha de un sistema para un vehículo y año concretos.

    Orden: índice del catálogo vivo (completo) -> compatibilidades locales ->
    web. Después se traen precios OE/OEM/AM y se verifica la aplicación.
    """
    import indice
    import web as capa_web

    sistema_norm = normalizar_sistema(sistema) or sistema
    palabras = claves(sistema_norm)
    items: dict[str, Item] = {}

    # 1. Índice del catálogo vivo: descubrimiento completo por sistema
    for fila in indice.buscar(marca, palabras, limite=500):
        titulo = fila.get("titulo") or ""
        if clasificar(titulo) != sistema_norm:
            continue
        items[fila["numero"].upper()] = Item(
            numero=fila["numero"], descripcion=titulo,
            sistema=sistema_norm, origen="casschoice",
        )

    # 2. Compatibilidades locales (dan modelo y año)
    locales = bot.buscar(marca, modelo, sistema_norm, anio, limite_vivo=0)
    for p in locales:
        clave = p.numero.upper()
        item = items.get(clave)
        if item is None:
            item = items[clave] = Item(numero=p.numero, descripcion=p.descripcion,
                                       sistema=p.sistema, origen="catalogo")
        item.modelos = list(p.modelos)
        item.anios = p.anios
        if p.modelos:
            item.score = 2
            item.evidencia = "catálogo local"

    # 3. Web (para lo que no está listado en CassChoice)
    if incluir_web:
        try:
            hallazgos = capa_web.buscar(marca, modelo, sistema_norm, max_paginas=5)
        except Exception:
            hallazgos = []
        for h in hallazgos:
            clave = h.numero.upper()
            if clave in items:
                continue
            blob = f"{h.titulo} {h.contexto}".lower()
            if palabras and not any(w in blob for w in palabras):
                continue
            items[clave] = Item(numero=h.numero, descripcion=h.contexto[:110],
                                sistema=sistema_norm, origen=f"web:{h.fuente}",
                                url=h.url)

    if not items:
        return []

    # 4. Precios y descripción reales desde CassChoice
    numeros = [i.numero for i in items.values()]
    try:
        vivo = bot.cass.query_commodity(numeros)
    except Exception:
        vivo = {}

    for clave, item in items.items():
        fila = vivo.get(item.numero) or vivo.get(clave) or {}
        productos = fila.get("products") or []
        if not productos:
            continue
        item.en_casschoice = True
        precios = _precios_por_tipo(productos)
        item.oe_marca, item.oe_usd = precios["oe"]
        item.oem_marca, item.oem_usd = precios["oem"]
        item.am_marca, item.am_usd = precios["am"]
        titulo = next((p.get("product_title") for p in productos if p.get("product_title")), "")
        if titulo:
            item.descripcion = titulo
        reemplazos = set()
        for p in productos:
            for rep in p.get("replace_parts_numbers") or []:
                if rep.get("parts_number"):
                    reemplazos.add(rep["parts_number"])
        item.reemplazos = sorted(reemplazos - {item.numero})

    # 5. Verificación de aplicación al vehículo y año
    pendientes = [i for i in items.values() if i.en_casschoice and i.score < 2]
    pendientes.sort(key=lambda i: (i.oe_usd is None, i.oe_usd or 0))
    for item in pendientes[:max_verificar]:
        try:
            score, evidencia, url = capa_web.verificar_aplicacion(
                item.numero, marca, modelo, anio, pausa=pausa)
        except Exception:
            score, evidencia, url = 0, "sin verificar", ""
        item.score = score
        item.evidencia = evidencia
        if url and not item.url:
            item.url = url

    salida = list(items.values())
    salida.sort(key=lambda i: (-i.score, not i.en_casschoice, i.descripcion.lower()))
    return salida


def resumen(items: list[Item]) -> dict:
    return {
        "total": len(items),
        "en_casschoice": sum(1 for i in items if i.en_casschoice),
        "verificados": sum(1 for i in items if i.verificado),
        "con_oe": sum(1 for i in items if i.oe_usd is not None),
        "con_oem": sum(1 for i in items if i.oem_usd is not None),
        "con_am": sum(1 for i in items if i.am_usd is not None),
    }


def exportar(items: list[Item], destino: Path | str, marca: str, anio: int | None,
             modelo: str | None, sistema: str) -> Path:
    """Exporta la ficha con el mismo formato de cotización de CassChoice."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Quotation"

    titulos = ["No.", "Part Number", "Required Brand", "Required Quantity", "Description",
               "Brand（OE）", "Price Type", "Tax-included Price",
               "Brand(OEM)", "Price Type", "Tax-included Price",
               "Brand(AM)", "Price Type", "Tax-included Price",
               "Verificado", "Evidencia", "Modelos", "Años", "Reemplazos", "Origen", "URL"]
    anchos = [5, 22, 14, 10, 40, 12, 12, 16, 12, 12, 16, 12, 12, 16,
              11, 22, 34, 12, 22, 18, 38]
    ws.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"

    for n, item in enumerate(items, start=1):
        ws.append([
            n, item.numero, marca, 1, item.descripcion,
            item.oe_marca, "Order Price" if item.oe_usd is not None else "",
            round(item.oe_usd, 2) if item.oe_usd is not None else "",
            item.oem_marca, "Order Price" if item.oem_usd is not None else "",
            round(item.oem_usd, 2) if item.oem_usd is not None else "",
            item.am_marca, "Order Price" if item.am_usd is not None else "",
            round(item.am_usd, 2) if item.am_usd is not None else "",
            "sí" if item.verificado else "no", item.evidencia,
            "; ".join(item.modelos), item.anios, ", ".join(item.reemplazos),
            item.origen, item.url,
        ])

    info = wb.create_sheet("Ficha")
    info.append(["Dato", "Valor"])
    for c in info[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    info.column_dimensions["A"].width = 30
    info.column_dimensions["B"].width = 46
    for k, v in [("Marca", marca), ("Año", anio or "todos"), ("Modelo", modelo or "todos"),
                 ("Sistema", NOMBRES.get(normalizar_sistema(sistema) or sistema, sistema))]:
        info.append([k, v])
    for k, v in resumen(items).items():
        info.append([k, v])

    wb.save(destino)
    return destino
