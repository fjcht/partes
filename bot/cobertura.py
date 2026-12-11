"""Desde qué año está cada marca en Venezuela y qué años cubre cada modelo.

Por qué existe: buscar «CHERY X1 2010 palier» solo trae listados de 2010. Pero
el número de parte no depende del año del carro: depende del motor y de la
plataforma. Un 473H-1307010 sirve a todo carro con motor SQR473, sea 2007 o
2015. Y un QQ3 2005 NO usa ese número, porque lleva motor SQR372/SQR472.

Este módulo da dos cosas:

  1. El rango real de años de cada marca y modelo en Venezuela, para barrer
     todos los años y no solo uno.
  2. El cruce por mecánica, para saber si dos modelos comparten número.

Los rangos salen de `partsbot.db` (compatibilidades con año de inicio y fin),
que a su vez viene del catálogo de CassChoice. Donde el catálogo no tiene el
dato, se marca `sin_verificar` en vez de inventar una fecha.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import familias

DB = Path(__file__).resolve().parent.parent / "partsbot" / "partsbot.db"

# ---------------------------------------------------------------------------
# Presencia de cada marca china en Venezuela
#
# `desde` es el primer año con modelos en el catálogo, no la fecha de la
# primera unidad vendida. Se usa como piso para barrer años, no como historia.
# ---------------------------------------------------------------------------
MARCAS = {
    "CHERY": {
        "desde": 2003, "hasta": 2024,
        "fuente": "partsbot.db: Amulet (A15) 2003-2010 es el modelo más antiguo",
        "modelos": {
            "Amulet": (2003, 2010), "Amulet (A15)": (2003, 2010),
            "QQ3": (2005, 2015), "QQ": (2005, 2015), "QQ6": (2007, 2013),
            "Tiggo": (2005, 2013), "Tiggo (T11)": (2005, 2013),
            "Tiggo 3": (2005, 2016), "Tiggo 5": (2013, 2020),
            "X1": (2007, 2015), "Arauca": (2006, 2012), "A1": (2007, 2013),
            "A3": (2008, 2013), "A5": (2006, 2012), "M1": (2008, 2013),
            "Cowin": (2007, 2012), "Face": (2008, 2013),
            "Orinoco": (2013, 2016), "Arrizo 5": (2018, 2023),
            "Arrizo 7": (2016, 2020), "Arrizo 8": (2022, 2024),
            "Tiggo 7": (2016, 2023), "Tiggo 7 Pro": (2020, 2024),
            "Tiggo 8": (2018, 2024), "Tiggo 8 Plus": (2020, 2024),
            "Tiggo 8 Pro": (2020, 2024), "Tiggo 8 Max": (2022, 2024),
            "Omoda 5": (2022, 2024),
        },
    },
    "BYD": {
        "desde": 2005, "hasta": 2024,
        "fuente": "partsbot.db: F3 2005-2021 es el modelo más antiguo",
        "modelos": {
            "F3": (2005, 2021), "F3-R": (2007, 2014), "F0": (2008, 2018),
            "F6": (2008, 2014), "G3": (2009, 2016), "L3": (2010, 2016),
            "M6": (2010, 2017), "G6": (2011, 2018), "S6": (2011, 2018),
            "Song Pro": (2019, 2024), "Tang": (2019, 2024),
            "Song Plus": (2021, 2024),
        },
    },
    "GEELY": {
        "desde": 2005, "hasta": 2024,
        "fuente": "partsbot.db: CK 2005-2024, 32 modelos",
        "modelos": {
            "CK": (2005, 2024), "Emgrand": (2010, 2024),
            "Coolray": (2019, 2024), "X70": (2020, 2024), "X90": (2021, 2024),
        },
    },
    "CHANGAN": {
        "desde": 2009, "hasta": 2024,
        "fuente": "partsbot.db: Alsvin 2009-2024 es el modelo más antiguo",
        "modelos": {
            "Alsvin": (2009, 2024), "CS35": (2012, 2024), "Eado": (2012, 2024),
            "CS75": (2013, 2024), "CS95": (2017, 2024),
            "CS35 Plus": (2018, 2024), "CS55 Plus": (2019, 2024),
            "CS75 Plus": (2019, 2024), "CS85 Coupe": (2019, 2024),
            "Eado Plus": (2020, 2024), "Hunter": (2020, 2024),
            "UNI-T": (2020, 2024), "UNI-K": (2021, 2024), "UNI-V": (2022, 2024),
        },
    },
    "HAVAL": {
        "desde": 2010, "hasta": 2024,
        "fuente": "partsbot.db: Haval 2010-2024",
        "modelos": {
            "H2": (2014, 2021), "H6": (2011, 2024), "Jolion": (2021, 2024),
        },
    },
    "GREATWALL": {
        "desde": 1996, "hasta": 2024,
        "fuente": "partsbot.db: Great Wall 1996-2024 (incluye pickups)",
        "modelos": {
            "Wingle": (2006, 2024), "Poer": (2020, 2024), "Steed": (1996, 2012),
        },
    },
    "GWM": {
        "desde": 2010, "hasta": 2023,
        "fuente": "partsbot.db: GWM 2010-2023, 11 modelos",
        "modelos": {},
    },
    "JETOUR": {
        "desde": 2018, "hasta": 2024,
        "fuente": "partsbot.db: Jetour 2018-2024, 6 modelos",
        "modelos": {
            "X70": (2018, 2024), "X90": (2019, 2024), "Dashing": (2022, 2024),
            "Traveler": (2023, 2024),
        },
    },
    "MG": {
        "desde": 2018, "hasta": 2024,
        "fuente": "partsbot.db: MG 2018-2024",
        "modelos": {
            "ZS": (2018, 2024), "MG 5": (2019, 2024), "MG 3": (2018, 2024),
            "HS": (2019, 2024),
        },
    },
    "SAICMAXUS": {
        "desde": 2016, "hasta": 2023,
        "fuente": "partsbot.db: Maxus 2016-2023, 12 modelos",
        "modelos": {"T60": (2017, 2023), "T70": (2018, 2023), "V80": (2016, 2023)},
    },
    "FOTON": {
        "desde": 2014, "hasta": 2019,
        "fuente": "partsbot.db: Foton 2014-2019 (1 modelo)",
        "modelos": {},
    },
    "BAIC": {
        "desde": 2017, "hasta": 2024,
        "fuente": "partsbot.db: BAIC 2017-2024",
        "modelos": {},
    },
    "EXEED": {
        "desde": 2019, "hasta": 2024,
        "fuente": "partsbot.db: Exeed 2019-2024",
        "modelos": {},
    },
    "OMODA": {
        "desde": 2022, "hasta": 2024,
        "fuente": "partsbot.db: Omoda 2022-2024",
        "modelos": {"Omoda 5": (2022, 2024)},
    },
    "JAECOO": {
        "desde": 2023, "hasta": 2024,
        "fuente": "partsbot.db: Jaecoo 2023-2024",
        "modelos": {},
    },
    "GACG": {
        "desde": 2018, "hasta": 2024,
        "fuente": "partsbot.db: GAC 2018-2024",
        "modelos": {},
    },
}

# JAC no está en el catálogo de CassChoice con años, pero es la marca china con
# más volumen en Venezuela. Se deja marcada para no inventarle rangos.
SIN_CATALOGO = {
    "JAC": "Sin años en partsbot.db. Es la marca china de mayor volumen en "
           "Venezuela (20.024 unidades ene-oct 2026), pero el catálogo no trae "
           "rangos: hay que sacarlos de la web.",
}


def _norm(texto: str | None) -> str:
    return (texto or "").strip().upper()


def rango(marca: str, modelo: str | None = None) -> tuple[int, int] | None:
    """Rango de años a barrer para una marca y modelo."""
    datos = MARCAS.get(_norm(marca))
    if not datos:
        return None
    if modelo:
        modelos = datos["modelos"]
        clave = _norm(modelo)
        if clave in {_norm(k) for k in modelos}:
            for k, v in modelos.items():
                if _norm(k) == clave:
                    return v
        # El modelo no está listado: se usa el rango de la marca
    return datos["desde"], datos["hasta"]


def anios(marca: str, modelo: str | None = None,
          paso: int = 1) -> list[int]:
    """Años a barrer. Con paso=3 se cubre el rango sin 20 consultas."""
    r = rango(marca, modelo)
    if not r:
        return []
    desde, hasta = r
    salida = list(range(desde, hasta + 1, max(1, paso)))
    if salida and salida[-1] != hasta:
        salida.append(hasta)
    return salida


def ficha(marca: str, modelo: str | None = None) -> dict:
    """Qué se sabe de la marca/modelo y de dónde sale."""
    datos = MARCAS.get(_norm(marca))
    if not datos:
        return {"marca": marca, "conocido": False,
                "nota": SIN_CATALOGO.get(_norm(marca), "Marca sin datos de años.")}
    r = rango(marca, modelo)
    return {
        "marca": _norm(marca),
        "modelo": modelo or "todos",
        "desde": r[0] if r else None,
        "hasta": r[1] if r else None,
        "conocido": True,
        "fuente": datos["fuente"],
        "modelos": sorted(datos["modelos"]),
    }


def comparten_mecanica(modelo_a: str, modelo_b: str) -> dict:
    """¿Dos modelos usan el mismo número de parte?

    Se responde por familia y por motor, no por parecido del nombre.
    """
    fa = familias.familia(modelo_a)
    fb = familias.familia(modelo_b)
    if fa and fa == fb:
        datos = familias.FAMILIAS[fa]
        return {"comparten": True, "familia": fa, "motor": datos["motor"],
                "nota": datos["nota"], "fuente": datos["fuente"]}
    ma = _motor_de_modelo(modelo_a)
    mb = _motor_de_modelo(modelo_b)
    if ma and ma == mb:
        return {"comparten": True, "familia": "", "motor": ma,
                "nota": f"Ambos usan el motor {ma}.",
                "fuente": familias.MOTORES[ma]["fuente"]}
    return {"comparten": False, "familia": "", "motor": "",
            "nota": f"{modelo_a} ({fa or 'sin familia'}) y {modelo_b} "
                    f"({fb or 'sin familia'}) no comparten mecánica verificada.",
            "fuente": ""}


def _motor_de_modelo(modelo: str) -> str | None:
    clave = _norm(modelo)
    for codigo, datos in familias.MOTORES.items():
        if any(_norm(m) == clave for m in datos["modelos"]):
            return codigo
    return None


def cobertura_db() -> dict[str, tuple[int, int, int]]:
    """Rangos reales leídos de partsbot.db: marca -> (desde, hasta, modelos)."""
    if not DB.exists():
        return {}
    salida: dict[str, tuple[int, int, int]] = {}
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        filas = con.execute(
            "select marca_vehiculo, min(anio_inicio), max(anio_fin), "
            "count(distinct modelo_vehiculo) from compatibilidades "
            "where anio_inicio is not null group by marca_vehiculo").fetchall()
        con.close()
    except Exception:
        return {}
    for marca, desde, hasta, modelos in filas:
        if marca:
            salida[_norm(marca)] = (int(desde), int(hasta), int(modelos))
    return salida


def main() -> int:
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print("Marca         Desde  Hasta  Modelos  Fuente")
    print("-" * 78)
    for marca, datos in sorted(MARCAS.items(), key=lambda kv: kv[1]["desde"]):
        print(f"{marca:12} {datos['desde']:6} {datos['hasta']:6} "
              f"{len(datos['modelos']):8}  {datos['fuente'][:34]}")
    for marca, nota in SIN_CATALOGO.items():
        print(f"{marca:12} {'?':>6} {'?':>6} {'?':>8}  {nota[:34]}")

    print("\nCruce de mecánica:")
    for a, b in [("QQ3", "X1"), ("X1", "Arauca"), ("Arauca", "Arauca S15"),
                 ("Tiggo", "A3"), ("Tiggo 7 Pro", "Tiggo 8")]:
        r = comparten_mecanica(a, b)
        marca = "SÍ" if r["comparten"] else "NO"
        print(f"  {a:14} vs {b:14} -> {marca:3} {r['motor'] or r['nota'][:40]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
