"""Bahía del motor y tren motriz de todos los modelos Chery de Venezuela.

Salida: Resultados\\CHERY_bahia_motor_tren_motriz.xlsx

Bahía del motor: motor, distribución, refrigeración, inyección, encendido,
alimentación y filtros de motor.
Tren motriz: embrague, transmisión, diferencial, palieres y homocinéticas.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from nombres import abreviar, traducir
from sistemas import clasificar

DB = r"C:\Users\chiri\Desktop\partes\partsbot\partsbot.db"
DESTINO = Path(r"C:\Users\chiri\Desktop\partes\Resultados\CHERY_bahia_motor_tren_motriz.xlsx")

VERDE = "C7FF35"
GRAFITO = "171C20"

BAHIA = {"motor", "distribucion", "refrigeracion", "inyeccion", "mantenimiento"}
TREN = {"transmision", "diferencial"}

# Descripciones que pertenecen a la bahía aunque el clasificador las mande a otro lado
BAHIA_EXTRA = (
    "engine", "cylinder head", "piston", "crankshaft", "camshaft", "timing",
    "water pump", "thermostat", "radiator", "injector", "throttle body",
    "ignition coil", "spark plug", "alternator", "starter motor", "turbocharger",
    "intake manifold", "exhaust manifold", "engine mount", "flywheel",
    "oil pump", "oil pan", "valve chamber", "cylinder liner",
    # español (nombres que llegan de la evidencia web)
    "base de motor", "soporte de motor", "anillos", "polea", "bobina",
    "sensor de posición del cigüeñal", "bomba de agua", "termostato", "culata",
    "pistón", "cigüeñal", "árbol de levas", "correa de distribución",
    "cadena de distribución", "inyector", "cuerpo de aceleración", "bujía",
    "alternador", "arranque", "turbocargador", "empacadura", "válvula",
    "bomba de aceite", "cárter", "múltiple de admisión", "múltiple de escape",
    "volante motor", "camisa de cilindro", "unidad de control del motor", "ecu",
)
TREN_EXTRA = (
    "clutch", "gearbox", "transmission", "differential", "half shaft", "cv joint",
    "drive shaft", "synchronizer", "gear box", "gear shift", "propeller shaft",
    # español
    "transmisión", "embrague", "diferencial", "palier", "junta homocinética",
    "árbol de transmisión", "caja de cambios", "sincronizador", "selector de cambios",
)


def _grupo(descripcion: str, numero: str) -> str:
    """Clasifica en bahía del motor o tren motriz. Fuera de eso devuelve ''.

    Manda el sistema del clasificador; las palabras clave solo rescatan piezas
    que el clasificador deja en «otros». Nunca se usa una palabra suelta como
    «bearing» o «axle», que meterían rodamientos de rueda y ejes de suspensión.
    """
    sistema = clasificar(descripcion or "", numero or "")
    bajo = (descripcion or "").lower()
    if sistema in TREN:
        return "Tren motriz"
    if sistema in BAHIA:
        return "Bahía del motor"
    if any(t in bajo for t in TREN_EXTRA):
        return "Tren motriz"
    if any(t in bajo for t in BAHIA_EXTRA):
        return "Bahía del motor"
    return ""


def _cabecera(ws, titulos, anchos):
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"


# ---------------------------------------------------------------------------
# Modelos Chery vendidos en Venezuela
#
# Los años salen de listados reales de TuCarro y del catálogo local. El motor
# permite cruzar los números viejos, que CassChoice no cataloga por modelo.
# ---------------------------------------------------------------------------
MODELOS_VE = [
    # modelo, desde, hasta, motor, fuente
    ("QQ3 (S11)", 2004, 2011, "SQR372 0.8 / SQR472 1.1", "drive.place, lusautoexpress"),
    ("QQ6 (S21)", 2006, 2010, "SQR473 1.3", "drive.place (QQ6 S21 1.3 MT)"),
    ("Arauca", 2006, 2012, "SQR473 1.3", "foro Mundo Chery VE (Arauca-QQ6-X1)"),
    ("A1", 2007, 2013, "SQR473 1.3", "foro Mundo Chery VE, ML VE «Arauca /a1 X1»"),
    ("A3", 2007, 2013, "SQR481 1.6/1.8", "catálogo local partsbot.db"),
    ("A5", 2006, 2012, "SQR473 1.3 / SQR481 1.6", "Alibaba «SQR473 para QQ6 A1 A5 M1 Cowin Arauca»"),
    ("Face", 2008, 2013, "SQR473 1.3", "nombre de exportación del A1 (sin verificar años)"),
    ("X1", 2010, 2015, "SQR473 1.3", "TuCarro VE (X1 2010, 2012, 2015)"),
    ("Orinoco", 2013, 2016, "4 cil. sedán", "TuCarro VE (Orinoco 2013, 2015, 2016)"),
    ("Tiggo (T11)", 2005, 2013, "SQR481 1.6/2.0", "catálogo local partsbot.db"),
    ("Tiggo 3", 2005, 2016, "SQR481 1.6/2.0", "catálogo local partsbot.db"),
    ("Tiggo 5", 2013, 2020, "SQR481/SQRE4G16", "catálogo local partsbot.db"),
    ("Tiggo 7", 2016, 2023, "SQRE4T15", "catálogo local partsbot.db"),
    ("Tiggo 7 Pro", 2020, 2024, "SQR4T15 1.5T/1.6T", "catálogo local partsbot.db"),
    ("Tiggo 8", 2018, 2024, "SQR4T15 1.5T/1.6T", "catálogo local partsbot.db"),
    ("Tiggo 8 Pro", 2020, 2024, "SQR4T15", "catálogo local partsbot.db"),
    ("Tiggo 8 Plus", 2020, 2024, "SQR4T15", "catálogo local partsbot.db"),
    ("Tiggo 8 Pro Max", 2022, 2024, "SQR4T15", "catálogo local partsbot.db"),
    ("Tiggo 8 Max", 2022, 2024, "SQR4T15", "catálogo local partsbot.db"),
    ("Arrizo 5", 2018, 2023, "SQRE4G15", "catálogo local partsbot.db"),
    ("Arrizo 8", 2022, 2024, "SQRF4J16", "catálogo local partsbot.db"),
    ("Omoda 5", 2022, 2024, "SQRF4J16", "catálogo local partsbot.db"),
    ("Amulet (A15)", 2003, 2010, "SQR481", "catálogo local partsbot.db"),
]

# modelo -> (desde, hasta) para completar los que no trae el catálogo
_RANGOS = {m: (d, h) for m, d, h, _mot, _f in MODELOS_VE}


def enriquecer_precios(lista: list[dict], cliente=None, lote: int = 40) -> dict:
    """Consulta CassChoice en vivo y devuelve numero -> {oe, oem, am, marcas, stock}.

    Si no hay cliente o falla la red, devuelve {} y la lista queda con el FOB local.
    """
    if cliente is None or not lista:
        return {}
    from cass import precio_usd

    salida: dict[str, dict] = {}
    numeros = [p["numero"] for p in lista]
    for i in range(0, len(numeros), lote):
        trozo = numeros[i:i + lote]
        try:
            vivo = cliente.query_commodity(trozo)
        except Exception:
            continue
        for numero, data in vivo.items():
            productos = data.get("products") or []
            if not productos:
                continue
            agg = {"oe": None, "oem": None, "am": None, "marcas": set(), "stock": 0}
            for prod in productos:
                tipo = (prod.get("brand_type") or "").upper()
                precio = precio_usd(prod)
                if prod.get("brand_name"):
                    agg["marcas"].add(prod["brand_name"])
                try:
                    agg["stock"] += int(prod.get("quantity") or 0)
                except (TypeError, ValueError):
                    pass
                clave = {"ORIGINAL": "oe", "OEM": "oem", "AFTERMARKET": "am"}.get(tipo)
                if clave and precio is not None:
                    if agg[clave] is None or precio < agg[clave]:
                        agg[clave] = precio
            agg["marcas"] = ", ".join(sorted(agg["marcas"]))
            salida[numero.upper()] = agg
    return salida


def main() -> None:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    filas = con.execute("""
        SELECT a.numero_oem, a.codigo_oe, a.codigo_oem, a.codigo_aftermarket,
               a.descripcion, a.precio_fob,
               c.modelo_vehiculo, c.anio_inicio, c.anio_fin
        FROM autopartes a
        JOIN compatibilidades c ON c.autoparte_id = a.id
        WHERE UPPER(c.marca_vehiculo) LIKE 'CHERY%'
    """).fetchall()

    # numero -> datos + modelos
    piezas: dict[str, dict] = {}
    for f in filas:
        numero = (f["numero_oem"] or f["codigo_oe"] or f["codigo_oem"]
                  or f["codigo_aftermarket"] or "").strip().upper()
        if not numero:
            continue
        grupo = _grupo(f["descripcion"], numero)
        if not grupo:
            continue
        p = piezas.setdefault(numero, {
            "numero": numero,
            "descripcion": f["descripcion"] or "",
            "nombre": traducir(f["descripcion"]),
            "grupo": grupo,
            "sistema": clasificar(f["descripcion"] or "", numero),
            "fob": f["precio_fob"],
            "modelos": {},
        })
        mod = (f["modelo_vehiculo"] or "").strip()
        if mod:
            ini, fin = f["anio_inicio"], f["anio_fin"]
            rango = f"{ini}-{fin}" if ini and fin else (str(ini) if ini else "")
            p["modelos"][mod] = rango

    # Completar con los modelos viejos por código de motor
    from familias import modelos_por_motor
    for p in piezas.values():
        for mod in modelos_por_motor(p["numero"]):
            if mod in p["modelos"]:
                continue
            ini, fin = _RANGOS.get(mod, (None, None))
            p["modelos"][mod] = f"{ini}-{fin}" if ini and fin else ""

    # Sumar los números confirmados por evidencia web (X1 y familia 473)
    try:
        import confirmar as _conf
        for f in _conf.listar("CHERY", None, None, None, solo_confirmados=False):
            numero = (f.get("numero") or "").strip().upper()
            if not numero:
                continue
            grupo = _grupo(f.get("nombre") or "", numero)
            if not grupo:
                continue
            p = piezas.setdefault(numero, {
                "numero": numero,
                "descripcion": f.get("nombre_en") or f.get("nombre") or "",
                "nombre": f.get("nombre") or f.get("nombre_en") or "",
                "grupo": grupo,
                "sistema": clasificar(f.get("nombre") or "", numero),
                "fob": None,
                "modelos": {},
            })
            for mod in modelos_por_motor(numero):
                if mod not in p["modelos"]:
                    ini, fin = _RANGOS.get(mod, (None, None))
                    p["modelos"][mod] = f"{ini}-{fin}" if ini and fin else ""
    except Exception as exc:
        print("aviso: sin números confirmados:", exc)

    lista = sorted(piezas.values(), key=lambda x: (x["grupo"], x["sistema"], x["numero"]))

    # Precios en vivo de CassChoice
    try:
        import cass
        cliente = cass.CassClient()
        cliente.login()
        precios = enriquecer_precios(lista, cliente)
    except Exception as exc:
        print("aviso: sin precios en vivo:", exc)
        precios = {}

    wb = Workbook()
    ws = wb.active
    ws.title = "Lista"
    _cabecera(ws, ["Grupo", "Sistema", "Nombre del repuesto", "Número de parte",
                   "Modelos y años que la usan", "Nº modelos", "Precio OE USD",
                   "Precio OEM USD", "Precio AM USD", "Precio venta USD",
                   "Estado del precio", "Stock", "Marcas del repuesto"],
              (16, 15, 44, 24, 72, 11, 13, 14, 13, 15, 17, 9, 24))
    for p in lista:
        pr = precios.get(p["numero"].upper(), {})
        base = pr.get("oe") or pr.get("am") or pr.get("oem") or p["fob"]
        tiene = bool(pr.get("oe") or pr.get("oem") or pr.get("am") or p["fob"])
        modelos_anios = "; ".join(
            f"{m} ({p['modelos'][m]})" if p["modelos"][m] else m
            for m in sorted(p["modelos"])
        )
        ws.append([
            p["grupo"], p["sistema"], abreviar(p["nombre"]), p["numero"],
            modelos_anios, len(p["modelos"]),
            round(pr["oe"], 2) if pr.get("oe") is not None else "",
            round(pr["oem"], 2) if pr.get("oem") is not None else "",
            round(pr["am"], 2) if pr.get("am") is not None else "",
            round(base * 1.06, 2) if base else "",
            "publicado" if tiene else "a cotizar",
            pr.get("stock", ""), pr.get("marcas", ""),
        ])

    # Hoja de modelos Chery en Venezuela
    mv = wb.create_sheet("Modelos Chery VE")
    _cabecera(mv, ["Modelo", "Desde", "Hasta", "Motor", "Números en esta lista",
                   "Datos en catálogo", "Fuente"],
              (24, 8, 8, 26, 20, 17, 52))
    for mod, desde, hasta, motor, fuente in MODELOS_VE:
        base_mod = mod.split(" (")[0]
        n = sum(1 for p in lista if mod in p["modelos"] or base_mod in p["modelos"])
        mv.append([mod, desde, hasta, motor, n,
                   "sí" if n else "sin números",
                   fuente])

    # Hoja por modelo
    pm = wb.create_sheet("Por modelo")
    _cabecera(pm, ["Modelo", "Grupo", "Nombre del repuesto", "Número de parte", "Años"],
              (24, 16, 44, 24, 14))
    for p in lista:
        for mod in sorted(p["modelos"]):
            pm.append([mod, p["grupo"], abreviar(p["nombre"]), p["numero"],
                       p["modelos"][mod]])

    # Resumen
    rs = wb.create_sheet("Resumen")
    _cabecera(rs, ["Dato", "Valor"], (46, 60))
    rs.append(["Total de números", len(lista)])
    rs.append(["Bahía del motor", sum(1 for p in lista if p["grupo"] == "Bahía del motor")])
    rs.append(["Tren motriz", sum(1 for p in lista if p["grupo"] == "Tren motriz")])
    rs.append(["Con precio en CassChoice", sum(1 for p in lista if p["numero"].upper() in precios)])
    rs.append(["Sin precio en CassChoice", sum(1 for p in lista if p["numero"].upper() not in precios)])
    rs.append(["Precio publicado", sum(1 for p in lista if (precios.get(p["numero"].upper()) or {}).get("oe")
                                       or (precios.get(p["numero"].upper()) or {}).get("oem")
                                       or (precios.get(p["numero"].upper()) or {}).get("am"))])
    rs.append(["A cotizar con CassChoice", sum(1 for p in lista if not (
        (precios.get(p["numero"].upper()) or {}).get("oe")
        or (precios.get(p["numero"].upper()) or {}).get("oem")
        or (precios.get(p["numero"].upper()) or {}).get("am")))])
    rs.append([])
    rs.append(["Modelos Chery en el catálogo", ""])
    for mod in sorted({m for p in lista for m in p["modelos"]}):
        rs.append([mod, sum(1 for p in lista if mod in p["modelos"])])

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    wb.save(DESTINO)
    print("xlsx:", DESTINO)
    print("números:", len(lista),
          "| bahía:", sum(1 for p in lista if p["grupo"] == "Bahía del motor"),
          "| tren:", sum(1 for p in lista if p["grupo"] == "Tren motriz"))


if __name__ == "__main__":
    main()
