"""Lectura de cotizaciones de CassChoice y su historial local.

CassChoice entrega la cotización en un .xlsx con una hoja «Sales Quotation» y
estas columnas: No., Part Number, Required Brand, Required Quantity, Description,
Brand（OE）, Price Type, Tax-included Price, Brand(OEM), ..., Brand(AM), ...

Aquí se leen, se guardan en un historial propio (bot/datos/partes.db) y se
pueden volver a exportar.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from openpyxl import load_workbook

DB = Path(__file__).resolve().parent / "datos" / "partes.db"

COLUMNAS = ["No.", "Part Number", "Required Brand", "Required Quantity", "Description",
            "Brand（OE）", "Price Type", "Tax-included Price",
            "Brand(OEM)", "Price Type", "Tax-included Price",
            "Brand(AM)", "Price Type", "Tax-included Price"]


def _num(valor) -> float | None:
    if valor is None or valor == "":
        return None
    try:
        return float(str(valor).replace(",", "."))
    except ValueError:
        return None


def leer(ruta: Path | str) -> list[dict]:
    """Lee una cotización de CassChoice y devuelve una fila por número."""
    ruta = Path(ruta)
    wb = load_workbook(ruta, read_only=True, data_only=True)
    hoja = wb["Sales Quotation"] if "Sales Quotation" in wb.sheetnames else wb.worksheets[0]

    filas = list(hoja.iter_rows(values_only=True))
    if not filas:
        return []

    # Localiza la fila de encabezado
    inicio = 0
    for i, fila in enumerate(filas[:10]):
        if fila and any(str(c).strip().lower() == "part number" for c in fila if c):
            inicio = i + 1
            break

    salida = []
    for fila in filas[inicio:]:
        if not fila or not fila[1]:
            continue
        valores = list(fila) + [None] * (14 - len(fila))
        salida.append({
            "numero": str(valores[1]).strip(),
            "marca_pedida": str(valores[2] or "").strip(),
            "cantidad": _num(valores[3]) or 1,
            "descripcion": str(valores[4] or "").strip(),
            "oe_marca": str(valores[5] or "").strip(),
            "oe_usd": _num(valores[7]),
            "oem_marca": str(valores[8] or "").strip(),
            "oem_usd": _num(valores[10]),
            "am_marca": str(valores[11] or "").strip(),
            "am_usd": _num(valores[13]),
        })
    return salida


def _conexion() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""
        CREATE TABLE IF NOT EXISTS cotizaciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            archivo TEXT, numero TEXT, marca_pedida TEXT, cantidad REAL,
            descripcion TEXT, oe_marca TEXT, oe_usd REAL,
            oem_marca TEXT, oem_usd REAL, am_marca TEXT, am_usd REAL,
            importado TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(archivo, numero)
        )
    """)
    con.commit()
    return con


def importar(ruta: Path | str) -> dict:
    """Guarda la cotización en el historial y devuelve un resumen."""
    ruta = Path(ruta)
    filas = leer(ruta)
    con = _conexion()
    nuevos = 0
    for f in filas:
        cur = con.execute(
            """INSERT OR IGNORE INTO cotizaciones
               (archivo, numero, marca_pedida, cantidad, descripcion,
                oe_marca, oe_usd, oem_marca, oem_usd, am_marca, am_usd)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (ruta.name, f["numero"], f["marca_pedida"], f["cantidad"], f["descripcion"],
             f["oe_marca"], f["oe_usd"], f["oem_marca"], f["oem_usd"],
             f["am_marca"], f["am_usd"]),
        )
        nuevos += cur.rowcount
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
    con.close()
    return {"archivo": ruta.name, "leidos": len(filas), "nuevos": nuevos, "en_historial": total}


def historial(limite: int = 500) -> list[dict]:
    con = _conexion()
    con.row_factory = sqlite3.Row
    filas = con.execute(
        "SELECT * FROM cotizaciones ORDER BY id DESC LIMIT ?", (limite,)
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]


def buscar_en_historial(numero: str) -> list[dict]:
    con = _conexion()
    con.row_factory = sqlite3.Row
    filas = con.execute(
        "SELECT * FROM cotizaciones WHERE UPPER(numero) = UPPER(?)", (numero,)
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]
