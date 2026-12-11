"""Nombres de parte en español para vender.

El catálogo de CassChoice trae los nombres en inglés ("Timing belt"). Aquí se
traducen a un nombre corto y comercial en español, que es lo que se usa en el
mostrador y en la publicación de venta.
"""

from __future__ import annotations

import re

# Términos completos primero (se buscan de más largo a más corto)
TERMINOS = {
    "timing belt kit": "Kit de correa de distribución",
    "timing belt tensioner": "Tensor de correa de distribución",
    "timing belt idler pulley": "Polea tensora de distribución",
    "timing belt": "Correa de distribución",
    "timing chain kit": "Kit de cadena de distribución",
    "timing chain": "Cadena de distribución",
    "timing tensioner": "Tensor de distribución",
    "timing cover": "Tapa de distribución",
    "idler pulley": "Polea tensora",
    "belt tensioner": "Tensor de correa",
    "belt pulley": "Polea de correa",
    "camshaft gear": "Engranaje de árbol de levas",
    "camshaft sprocket": "Piñón de árbol de levas",
    "crankshaft pulley": "Polea del cigüeñal",
    "camshaft adjuster valve": "Válvula reguladora del árbol de levas",
    "intake camshaft adjuster": "Regulador del árbol de levas de admisión",
    "camshaft position sensor": "Sensor de posición del árbol de levas",
    "camshaft oil seal": "Retén del árbol de levas",
    "crankshaft rear oil seal": "Retén trasero del cigüeñal",
    "crankshaft oil seal": "Retén del cigüeñal",
    "brake pad": "Pastilla de freno",
    "brake pads": "Pastillas de freno",
    "brake disc": "Disco de freno",
    "brake master cylinder": "Cilindro maestro de freno",
    "brake light switch": "Interruptor de luz de freno",
    "brake hose": "Manguera de freno",
    "brake caliper": "Caliper de freno",
    "hand brake cable": "Cable de freno de mano",
    "abs sensor": "Sensor ABS",
    "shock absorber": "Amortiguador",
    "ball joint": "Rótula",
    "control arm": "Brazo de control",
    "balance bar ball joint": "Rótula de barra estabilizadora",
    "stabilizer link": "Eslabón estabilizador",
    "wheel bearing": "Rodamiento de rueda",
    "wheel bearing unit": "Maza de rueda con rodamiento",
    "tie rod end": "Terminal de dirección",
    "tie rod": "Barra de dirección",
    "rack and pinion": "Cremallera de dirección",
    "steering rack": "Cremallera de dirección",
    "water pump": "Bomba de agua",
    "water pipe": "Tubo de agua",
    "radiator hose": "Manguera de radiador",
    "radiator": "Radiador",
    "thermostat": "Termostato",
    "cooling fan": "Electroventilador",
    "fan blade": "Aspa de ventilador",
    "expansion tank": "Tanque de expansión",
    "condenser": "Condensador de aire acondicionado",
    "compressor": "Compresor de aire acondicionado",
    "evaporator": "Evaporador de aire acondicionado",
    "fuel injector": "Inyector",
    "injector": "Inyector",
    "fuel pump": "Bomba de gasolina",
    "fuel filter": "Filtro de gasolina",
    "oil filter": "Filtro de aceite",
    "air filter": "Filtro de aire",
    "cabin filter": "Filtro de cabina",
    "throttle body": "Cuerpo de aceleración",
    "ignition coil": "Bobina de encendido",
    "spark plug": "Bujía",
    "alternator": "Alternador",
    "starter": "Arranque",
    "battery": "Batería",
    "headlight": "Faro delantero",
    "taillight": "Faro trasero",
    "fog light": "Faro antiniebla",
    "bumper": "Parachoques",
    "front bumper": "Parachoques delantero",
    "rear bumper": "Parachoques trasero",
    "bumper trim strip": "Moldura de parachoques",
    "front windshield": "Parabrisas delantero",
    "windshield": "Parabrisas",
    "door": "Puerta",
    "door handle": "Manija de puerta",
    "door frame seal": "Sello de marco de puerta",
    "hood": "Capó",
    "fender": "Guardafango",
    "grille": "Parrilla",
    "center grille emblem": "Emblema de parrilla",
    "mirror": "Espejo retrovisor",
    "clutch disc": "Disco de embrague",
    "clutch kit": "Kit de embrague",
    "clutch cover": "Plato de embrague",
    "half shaft": "Palier",
    "cv joint": "Junta homocinética",
    "drive shaft": "Árbol de transmisión",
    "differential": "Diferencial",
    "engine mount": "Soporte de motor",
    "cylinder head gasket": "Empacadura de culata",
    "head gasket": "Empacadura de culata",
    "valve chamber cover gasket": "Empacadura de tapa de válvulas",
    "oil pan gasket": "Empacadura de cárter",
    "gasket": "Empacadura",
    "piston": "Pistón",
    "piston ring": "Anillo de pistón",
    "connecting rod": "Biela",
    "crankshaft": "Cigüeñal",
    "camshaft": "Árbol de levas",
    "cylinder liner": "Camisa de cilindro",
    "intake valve": "Válvula de admisión",
    "exhaust valve": "Válvula de escape",
    "valve": "Válvula",
    "turbocharger": "Turbocargador",
    "oil pump": "Bomba de aceite",
    "engine belt": "Correa de motor",
    "engine oil drain screw gasket": "Empacadura del tapón de aceite",
    "wiper blade": "Plumilla limpiaparabrisas",
    "screw": "Tornillo",
    "nut": "Tuerca",
    "bolt": "Perno",
    "buckle": "Hebilla",
    "rubber ring": "Anillo de goma",
    "bushing": "Buje",
    "seal": "Retén",
    "hose": "Manguera",
    "pipe": "Tubo",
    "sensor": "Sensor",
    "switch": "Interruptor",
    "relay": "Relé",
    "fuse": "Fusible",
    "lamp": "Lámpara",
    "filter": "Filtro",
    "pump": "Bomba",
    "belt": "Correa",
    "chain": "Cadena",
    "pulley": "Polea",
    "tensioner": "Tensor",
    "bearing": "Rodamiento",
    "spring": "Resorte",
    "disc": "Disco",
    "pad": "Pastilla",
    "valve cover": "Tapa de válvulas",
    "oil seal": "Retén de aceite",
    "water temperature sensor": "Sensor de temperatura del agua",
    "connecting plate": "Placa de conexión",
}

_ORDEN = sorted(TERMINOS, key=len, reverse=True)


def traducir(nombre_en: str | None) -> str:
    """Traduce un nombre de parte al español. Si no lo conoce, lo deja igual."""
    if not nombre_en:
        return ""
    texto = re.sub(r"\s+", " ", str(nombre_en)).strip()
    bajo = texto.lower()

    # Coincidencia exacta
    if bajo in TERMINOS:
        return TERMINOS[bajo]

    # Coincidencia por término contenido (el más largo gana)
    for termino in _ORDEN:
        if re.search(rf"\b{re.escape(termino)}\b", bajo):
            return TERMINOS[termino]

    return texto


def limpiar(contexto: str | None) -> str:
    """Saca un nombre corto de un contexto largo de búsqueda."""
    if not contexto:
        return ""
    texto = re.sub(r"\s+", " ", str(contexto)).strip()
    # Corta en el primer separador típico de las fichas web
    for sep in (" Chery ", " CHERY ", " (", " - ", " | ", " Número", " OEM"):
        if sep in texto:
            texto = texto.split(sep)[0]
    return texto.strip(" .,-")[:60]


# ---------------------------------------------------------------------------
# Estilo de la lista de precios del taller (LISTA DE PRECIOS ... ONLINE.pdf)
#
# En el mostrador se lee «AMORT. DEL. RH/LH FIESTA POW,MOVE,MAX»: nombre
# abreviado + posición + vehículo. Aquí se abrevia el nombre igual.
# ---------------------------------------------------------------------------

ABREVIATURAS = {
    "amortiguador": "AMORT.",
    "amortiguadores": "AMORT.",
    "delantero": "DEL.",
    "delantera": "DEL.",
    "trasero": "TRAS.",
    "trasera": "TRAS.",
    "derecho": "RH",
    "derecha": "RH",
    "izquierdo": "LH",
    "izquierda": "LH",
    "distribución": "DISTRIB.",
    "distribucion": "DISTRIB.",
    "refrigeración": "REFRIG.",
    "refrigeracion": "REFRIG.",
    "transmisión": "TRANS.",
    "transmision": "TRANS.",
    "dirección": "DIR.",
    "direccion": "DIR.",
    "suspensión": "SUSP.",
    "suspension": "SUSP.",
    "empacadura": "EMPAC.",
    "empacaduras": "EMPAC.",
    "válvula": "VÁLV.",
    "valvula": "VÁLV.",
    "válvulas": "VÁLV.",
    "cilindro": "CIL.",
    "juego": "JGO.",
    "conchas": "CONCHAS",
    "bancada": "BANCADA",
    "biela": "BIELA",
    "cigüeñal": "CIGÜEÑAL",
    "cigueñal": "CIGÜEÑAL",
    "estopera": "ESTOPERA",
    "retén": "RETÉN",
    "reten": "RETÉN",
    "polea": "POLEA",
    "tensor": "TENSOR",
    "correa": "CORREA",
    "pastilla": "PAST.",
    "pastillas": "PAST.",
    "bomba": "BOMBA",
    "agua": "AGUA",
    "aceite": "ACEITE",
    "culata": "CULATA",
    "motor": "MOT.",
    "unidad": "UND",
    "kit": "KIT",
    "completo": "COMP.",
    "completa": "COMP.",
    "del": "DEL.",
    "izq": "LH",
    "der": "RH",
}

_ORDEN_ABR = sorted(ABREVIATURAS, key=len, reverse=True)


def abreviar(nombre: str | None) -> str:
    """Abrevia un nombre de parte al estilo de la lista de precios del taller."""
    if not nombre:
        return ""
    texto = re.sub(r"\s+", " ", str(nombre)).strip()
    for palabra in _ORDEN_ABR:
        patron = rf"\b{re.escape(palabra)}\b"
        texto = re.sub(patron, ABREVIATURAS[palabra], texto, flags=re.IGNORECASE)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto.upper()
