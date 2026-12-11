"""Índice local del catálogo vivo de CassChoice.

CassChoice no tiene búsqueda por palabra clave, pero sí permite recorrer el
catálogo por marca en páginas de 1000. Se recorre una vez, se guarda en
`datos/partes.db` (tabla `catalogo_vivo`) y desde ahí las búsquedas por sistema
son instantáneas y completas.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from cass import precio_usd

DB = Path(__file__).resolve().parent / "datos" / "partes.db"


def _conexion() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, check_same_thread=False)
    con.execute("""
        CREATE TABLE IF NOT EXISTS catalogo_vivo (
            marca TEXT NOT NULL,
            numero TEXT NOT NULL,
            titulo TEXT,
            categoria TEXT,
            oe_marca TEXT, oe_usd REAL,
            oem_marca TEXT, oem_usd REAL,
            am_marca TEXT, am_usd REAL,
            reemplazos TEXT,
            actualizado TEXT,
            PRIMARY KEY (marca, numero)
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_vivo_titulo ON catalogo_vivo(titulo)")
    con.commit()
    return con


def _agregar(productos: list[dict]) -> dict:
    salida = {"oe_marca": "", "oe_usd": None, "oem_marca": "", "oem_usd": None,
              "am_marca": "", "am_usd": None, "titulo": "", "categoria": "",
              "reemplazos": set()}
    for p in productos:
        tipo = (p.get("brand_type") or "").upper()
        marca = p.get("brand_name") or ""
        precio = precio_usd(p)
        clave = {"ORIGINAL": "oe", "OEM": "oem", "AFTERMARKET": "am"}.get(tipo)
        if clave:
            m_act, p_act = salida[f"{clave}_marca"], salida[f"{clave}_usd"]
            if precio is not None and (p_act is None or precio < p_act):
                salida[f"{clave}_marca"], salida[f"{clave}_usd"] = marca, precio
            elif precio is None and not m_act:
                salida[f"{clave}_marca"] = marca
        if not salida["titulo"] and p.get("product_title"):
            salida["titulo"] = p["product_title"]
        if not salida["categoria"] and p.get("category_name"):
            salida["categoria"] = p["category_name"]
        for rep in p.get("replace_parts_numbers") or []:
            if rep.get("parts_number"):
                salida["reemplazos"].add(rep["parts_number"])
    salida["reemplazos"] = ",".join(sorted(salida["reemplazos"]))
    return salida


def indexar(cliente, marca: str, tamano: int = 1000, max_paginas: int = 12,
            progreso=None) -> dict:
    """Recorre el catálogo de una marca y lo guarda. Devuelve un resumen."""
    con = _conexion()
    vistos: set[str] = set()
    ahora = datetime.now().isoformat(timespec="seconds")
    paginas = 0

    for pagina in range(1, max_paginas + 1):
        datos = cliente.by_category(marca, pagina=pagina, tamano=tamano)
        filas = datos.get("results") or []
        if not filas:
            break
        paginas += 1
        for fila in filas:
            numero = (fila.get("parts_number") or "").strip()
            if not numero or numero in vistos:
                continue
            vistos.add(numero)
            agg = _agregar(fila.get("products") or [])
            con.execute(
                """INSERT INTO catalogo_vivo
                   (marca, numero, titulo, categoria, oe_marca, oe_usd, oem_marca, oem_usd,
                    am_marca, am_usd, reemplazos, actualizado)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(marca, numero) DO UPDATE SET
                     titulo=excluded.titulo, categoria=excluded.categoria,
                     oe_marca=excluded.oe_marca, oe_usd=excluded.oe_usd,
                     oem_marca=excluded.oem_marca, oem_usd=excluded.oem_usd,
                     am_marca=excluded.am_marca, am_usd=excluded.am_usd,
                     reemplazos=excluded.reemplazos, actualizado=excluded.actualizado""",
                (marca.upper(), numero, agg["titulo"], agg["categoria"],
                 agg["oe_marca"], agg["oe_usd"], agg["oem_marca"], agg["oem_usd"],
                 agg["am_marca"], agg["am_usd"], agg["reemplazos"], ahora),
            )
        con.commit()
        if progreso:
            progreso(pagina, len(vistos))

    con.close()
    return {"marca": marca.upper(), "numeros": len(vistos), "paginas": paginas}


def buscar(marca: str, palabras: list[str], limite: int = 400) -> list[dict]:
    """Busca en el índice por palabras del sistema (en el título o categoría)."""
    if not palabras:
        return []
    con = _conexion()
    con.row_factory = sqlite3.Row
    condiciones = " OR ".join(
        ["LOWER(COALESCE(titulo,'') || ' ' || COALESCE(categoria,'')) LIKE ?"] * len(palabras)
    )
    params = [f"%{p.lower()}%" for p in palabras]
    filas = con.execute(
        f"""SELECT * FROM catalogo_vivo
            WHERE UPPER(marca) = UPPER(?) AND ({condiciones})
            ORDER BY titulo LIMIT ?""",
        [marca, *params, limite],
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]


def estado() -> list[dict]:
    con = _conexion()
    con.row_factory = sqlite3.Row
    filas = con.execute(
        """SELECT marca, COUNT(*) AS numeros, MAX(actualizado) AS actualizado
           FROM catalogo_vivo GROUP BY marca ORDER BY numeros DESC"""
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]
