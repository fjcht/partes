"""Marcas chinas: lista de trabajo y detección."""

CHINAS = [
    "BYD", "GEELY", "CHERY", "CHANGAN", "HAVAL", "JETOUR", "GREATWALL",
    "MG", "GWM", "SAICMAXUS", "GACG", "BAIC", "EXEED", "FOTON", "JAECOO",
    "LYNK & CO", "OMODA", "AOLAIQI", "AFS", "DONGFENG", "FAW", "JAC",
    "LIFAN", "MAXUS", "ROEWE", "WULING", "BAOJUN", "KAIYI", "SWM",
    "ZOTYE", "SOUEAST", "KARRY", "DFSK", "JMC", "LEAPMOTOR", "NIO", "XPENG",
]

_MAYUS = {m.upper() for m in CHINAS}


def es_china(marca: str | None) -> bool:
    if not marca:
        return False
    base = marca.upper().split("_")[0].strip()
    return base in _MAYUS
