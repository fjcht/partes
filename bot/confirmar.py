"""Confirmación de números de parte por coincidencia entre plataformas.

Regla del dueño: un número se da por confirmado cuando aparece en 3 o más
plataformas independientes para el mismo vehículo. Si aparece otro número
distinto también confirmado, se agrega como alternativa.

Guarda la evidencia en `datos/partes.db` (tabla `evidencias`) y exporta en el
formato de importación masiva de CassChoice: Part Number, Parts Brand, Quantity.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

DB = Path(__file__).resolve().parent / "datos" / "partes.db"
MINIMO = 3


def _conexion() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, check_same_thread=False)
    con.execute("""
        CREATE TABLE IF NOT EXISTS evidencias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT NOT NULL,
            plataforma TEXT NOT NULL,
            url TEXT,
            contexto TEXT,
            consulta TEXT,
            marca TEXT,
            modelo TEXT,
            anio INTEGER,
            sistema TEXT,
            fecha TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(numero, plataforma, url, modelo)
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_ev_num ON evidencias(numero)")
    columnas = {f[1] for f in con.execute("PRAGMA table_info(evidencias)")}
    if "nombre" not in columnas:
        con.execute("ALTER TABLE evidencias ADD COLUMN nombre TEXT")
    if "nombre_en" not in columnas:
        con.execute("ALTER TABLE evidencias ADD COLUMN nombre_en TEXT")
    if "etiqueta" not in columnas:
        con.execute("ALTER TABLE evidencias ADD COLUMN etiqueta TEXT")
    con.commit()
    return con


def marcar_etiqueta(numero: str, texto: str) -> int:
    """Marca que el número fue leído en la etiqueta original de la caja.

    Es la evidencia más fuerte: la trae el dueño en foto, impresa por el
    fabricante. Devuelve cuántas filas se actualizaron.
    """
    con = _conexion()
    cur = con.execute(
        "UPDATE evidencias SET etiqueta=? WHERE UPPER(numero)=UPPER(?)",
        (texto[:300], numero.strip().upper()),
    )
    con.commit()
    n = cur.rowcount
    con.close()
    return n


def registrar(numero: str, plataforma: str, url: str = "", contexto: str = "",
              consulta: str = "", marca: str = "", modelo: str = "",
              anio: int | None = None, sistema: str = "",
              nombre: str = "", nombre_en: str = "") -> bool:
    """Guarda una evidencia. Devuelve True si era nueva."""
    import nombres as N

    if not nombre:
        nombre = N.traducir(nombre_en or N.limpiar(contexto))
    con = _conexion()
    cur = con.execute(
        """INSERT OR IGNORE INTO evidencias
           (numero, plataforma, url, contexto, consulta, marca, modelo, anio, sistema,
            nombre, nombre_en, fecha)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (numero.strip().upper(), plataforma.strip().lower(), url, contexto[:400],
         consulta, marca, modelo, anio, sistema, nombre, nombre_en,
         datetime.now().isoformat(timespec="seconds")),
    )
    con.commit()
    nuevo = cur.rowcount > 0
    if not nuevo and nombre:
        con.execute(
            "UPDATE evidencias SET nombre=COALESCE(NULLIF(nombre,''),?), "
            "nombre_en=COALESCE(NULLIF(nombre_en,''),?) WHERE UPPER(numero)=UPPER(?)",
            (nombre, nombre_en, numero.strip().upper()),
        )
        con.commit()
    con.close()
    return nuevo


def plataformas(numero: str) -> list[str]:
    con = _conexion()
    filas = con.execute(
        "SELECT DISTINCT plataforma FROM evidencias WHERE UPPER(numero)=UPPER(?)",
        (numero,),
    ).fetchall()
    con.close()
    return sorted(f[0] for f in filas)


def estado(numero: str) -> dict:
    plats = plataformas(numero)
    return {
        "numero": numero,
        "plataformas": plats,
        "n_plataformas": len(plats),
        "confirmado": len(plats) >= MINIMO,
    }


def listar(marca: str | None = None, modelo: str | None = None,
           anio: int | None = None, sistema: str | None = None,
           solo_confirmados: bool = True) -> list[dict]:
    """Números con su conteo de plataformas."""
    con = _conexion()
    con.row_factory = sqlite3.Row
    sql = "SELECT numero, COUNT(DISTINCT plataforma) AS n, GROUP_CONCAT(DISTINCT plataforma) AS plats, " \
          "MIN(contexto) AS contexto, MIN(marca) AS marca, MIN(modelo) AS modelo, " \
          "MIN(anio) AS anio, MIN(sistema) AS sistema, " \
          "MAX(NULLIF(nombre,'')) AS nombre, MAX(NULLIF(nombre_en,'')) AS nombre_en, " \
          "MAX(NULLIF(etiqueta,'')) AS etiqueta " \
          "FROM evidencias WHERE 1=1"
    params: list = []
    if marca:
        sql += " AND UPPER(marca)=UPPER(?)"
        params.append(marca)
    if modelo:
        sql += " AND UPPER(modelo) LIKE UPPER(?)"
        params.append(f"%{modelo}%")
    if anio:
        sql += " AND (anio IS NULL OR anio=?)"
        params.append(anio)
    if sistema:
        sql += " AND UPPER(sistema)=UPPER(?)"
        params.append(sistema)
    sql += " GROUP BY numero"
    if solo_confirmados:
        sql += f" HAVING COUNT(DISTINCT plataforma) >= {MINIMO}"
    sql += " ORDER BY n DESC, numero"
    filas = con.execute(sql, params).fetchall()
    con.close()
    salida = []
    for f in filas:
        d = dict(f)
        d["plataformas"] = (d.pop("plats") or "").split(",")
        salida.append(d)
    return salida


def exportar_bulk(destino: Path | str, marca: str, modelo: str | None = None,
                  anio: int | None = None, sistema: str | None = None,
                  cantidad: int = 1, cliente=None, margen: float = 0.06) -> Path:
    """Genera el .xlsx con el formato de importación masiva de CassChoice.

    Hoja Sheet1: Part Number, Parts Brand, Quantity (lo que se envía a CassChoice).
    Hoja Venta: número, nombre en español, sistema, precios y plataformas (para vender).
    Hoja Evidencia: plataformas que confirman cada número.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from familias import comparte, ficha, hermanos, cruce, modelos_por_motor
    from nombres import abreviar

    filas = listar(marca, modelo, anio, sistema, solo_confirmados=True)
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)

    # Precios OE / OEM / AM desde CassChoice
    precios: dict[str, dict] = {}
    if cliente is not None and filas:
        try:
            vivo = cliente.query_commodity([f["numero"] for f in filas])
        except Exception:
            vivo = {}
        from cass import precio_usd
        for numero, data in vivo.items():
            agg = {"oe": None, "oem": None, "am": None, "marcas": set()}
            for p in data.get("products") or []:
                tipo = (p.get("brand_type") or "").upper()
                precio = precio_usd(p)
                if p.get("brand_name"):
                    agg["marcas"].add(p["brand_name"])
                clave = {"ORIGINAL": "oe", "OEM": "oem", "AFTERMARKET": "am"}.get(tipo)
                if clave and precio is not None:
                    if agg[clave] is None or precio < agg[clave]:
                        agg[clave] = precio
            agg["marcas"] = ", ".join(sorted(agg["marcas"]))
            precios[numero.upper()] = agg

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"

    # ------------------------------------------------- Lista de venta (primera)
    venta_lista = wb.create_sheet("Lista de venta", 0)
    cab_lv = ["Nombre del repuesto", "Número de parte", "Modelos que la usan"]
    venta_lista.append(cab_lv)
    for c in venta_lista[1]:
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=11)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for ancho, col in zip((46, 24, 62), "ABC"):
        venta_lista.column_dimensions[col].width = ancho
    venta_lista.freeze_panes = "A2"

    for f in filas:
        info = cruce(f["numero"])
        modelos = ", ".join(info["modelos"]) or comparte(f.get("modelo") or modelo) or "sin verificar"
        venta_lista.append([
            abreviar(f.get("nombre") or f.get("nombre_en") or ""),
            f["numero"],
            modelos,
        ])
    ws.append(["Part Number", "Parts Brand", "Quantity"])
    for c in ws[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 10

    for f in filas:
        ws.append([f["numero"], marca.upper(), cantidad])

    # ---------------------------------------------------------------- Venta
    venta = wb.create_sheet("Venta")
    titulos = ["Número de parte", "Nombre de la parte", "Nombre original", "Sistema",
               "Marca", "Modelo", "Comparte con", "Año", "Precio OE USD", "Precio OEM USD",
               "Precio AM USD", "Precio venta USD", "Marcas del repuesto",
               "Etiqueta original", "Plataformas", "Confirmado"]
    anchos = [22, 38, 34, 14, 12, 20, 26, 8, 13, 14, 13, 15, 22, 40, 44, 11]
    venta.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = venta.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        venta.column_dimensions[get_column_letter(i)].width = a
    venta.freeze_panes = "A2"

    for f in filas:
        pr = precios.get(f["numero"].upper(), {})
        base = pr.get("oe") or pr.get("am") or pr.get("oem")
        modelos_motor = modelos_por_motor(f["numero"])
        comparte_con = ", ".join(modelos_motor) if modelos_motor else comparte(f.get("modelo") or modelo)
        venta.append([
            f["numero"], f.get("nombre") or "", f.get("nombre_en") or "",
            f.get("sistema") or "", marca.upper(), f.get("modelo") or "",
            comparte_con, f.get("anio") or "",
            round(pr["oe"], 2) if pr.get("oe") is not None else "",
            round(pr["oem"], 2) if pr.get("oem") is not None else "",
            round(pr["am"], 2) if pr.get("am") is not None else "",
            round(base * (1 + margen), 2) if base is not None else "",
            pr.get("marcas") or "", f.get("etiqueta") or "",
            ", ".join(f["plataformas"]), "sí",
        ])

    detalle = wb.create_sheet("Evidencia")
    detalle.append(["Número", "Nombre", "Plataformas", "Nº", "Etiqueta original", "Contexto"])
    for c in detalle[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    for ancho, col in zip((24, 34, 46, 6, 40, 70), "ABCDEF"):
        detalle.column_dimensions[col].width = ancho
    for f in filas:
        detalle.append([f["numero"], f.get("nombre") or "", ", ".join(f["plataformas"]),
                        f["n"], f.get("etiqueta") or "", (f.get("contexto") or "")[:200]])

    # ------------------------------------------------------------ Versiones
    ver = wb.create_sheet("Versiones")
    ver.append(["Dato", "Valor"])
    for c in ver[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    ver.column_dimensions["A"].width = 26
    ver.column_dimensions["B"].width = 70

    fam = ficha(modelo)
    if fam:
        ver.append(["Familia", fam["familia"]])
        ver.append(["Motor", fam["motor"]])
        ver.append(["Plataforma", fam["plataforma"]])
        ver.append(["Nombres comerciales", ", ".join(fam["nombres"])])
        ver.append(["Comparte repuestos con", ", ".join(hermanos(modelo))])
        ver.append(["Nota", fam["nota"]])
    else:
        ver.append(["Familia", "sin mapear"])

    ver.append([])
    ver.append(["Números en esta lista", len(filas)])
    ver.append(["Sirven también para", ", ".join(hermanos(modelo)) or "—"])

    # ------------------------------------------------------- Cruce
    cruce_ws = wb.create_sheet("Cruce")
    cab_cruce = ["Número de parte", "Nombre de la parte", "Motor",
                 "Modelos que lo usan", "Nº modelos", "Fuente del cruce"]
    cruce_ws.append(cab_cruce)
    for c in cruce_ws[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for ancho, col in zip((22, 38, 12, 52, 11, 60), "ABCDEF"):
        cruce_ws.column_dimensions[col].width = ancho
    cruce_ws.freeze_panes = "A2"

    for f in filas:
        info = cruce(f["numero"])
        cruce_ws.append([
            f["numero"], f.get("nombre") or "", info["motor"] or "sin identificar",
            ", ".join(info["modelos"]) or "sin verificar",
            len(info["modelos"]), info["fuente"] or "",
        ])

    # ------------------------------------------------------- Por modelo
    por_mod = wb.create_sheet("Por modelo")
    cab = ["Modelo", "Número de parte", "Nombre de la parte", "Sistema",
           "Precio venta USD", "Confirmado"]
    por_mod.append(cab)
    for c in por_mod[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    for ancho, col in zip((20, 22, 38, 14, 15, 11), "ABCDEF"):
        por_mod.column_dimensions[col].width = ancho
    por_mod.freeze_panes = "A2"

    modelos_lista = [modelo] if modelo else []
    for f in filas:
        for m in modelos_por_motor(f["numero"]):
            if m.upper() not in {x.upper() for x in modelos_lista}:
                modelos_lista.append(m)
    for h in hermanos(modelo):
        if h.upper() not in {x.upper() for x in modelos_lista}:
            modelos_lista.append(h)
    for f in filas:
        pr = precios.get(f["numero"].upper(), {})
        base = pr.get("oe") or pr.get("am") or pr.get("oem")
        destino_modelos = modelos_por_motor(f["numero"]) or ([modelo] if modelo else [])
        for mod in destino_modelos:
            por_mod.append([
                mod, f["numero"], f.get("nombre") or "", f.get("sistema") or "",
                round(base * (1 + margen), 2) if base is not None else "", "sí",
            ])

    wb.save(destino)
    return destino
