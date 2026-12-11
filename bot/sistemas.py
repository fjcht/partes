"""Clasificación de repuestos por sistema del vehículo.

Las descripciones del catálogo vienen en inglés (CassChoice). Aquí se mapean a
los sistemas con los que trabaja el taller, usando patrones sobre la descripción
y sobre el número de parte.
"""

import re

# Orden = prioridad. El primer sistema que coincide gana.
SISTEMAS = [
    ("frenos", [
        r"\bbrake", r"\babs\b", r"\bcaliper\b", r"\bbrake pad", r"\bbrake disc\b",
        r"\bdisc brake\b", r"\bbrake rotor\b", r"\bhandbrake\b", r"\bparking brake\b",
        r"\bservo\b",
    ]),
    ("direccion", [
        r"\bsteering", r"\btie rod\b", r"\brack and pinion\b", r"\bsteering column\b",
        r"\bsteering gear\b", r"\bpower steering\b",
    ]),
    ("transmision", [
        r"\btransmission\b", r"\bgearbox\b", r"\bclutch\b", r"\bsynchronizer\b",
        r"\bgear shift\b", r"\bshift lever\b", r"\bhalf shaft\b", r"\bcv joint\b",
        r"\bdrive shaft\b.*\btrans", r"\bgear set\b", r"\bgear wheel\b",
        r"\bspeed gear\b", r"\bgear position\b", r"\bgear ratio\b",
        r"\btransmission gear\b",
    ]),
    ("diferencial", [
        r"\bdifferential\b", r"\bfinal drive\b", r"\bpropeller shaft\b",
        r"\bdifferential lock\b", r"\brear axle\b",
    ]),
    ("refrigeracion", [
        r"\bradiator\b", r"\bcoolant\b", r"\bwater pipe\b", r"\bwater pump\b",
        r"\bthermostat\b", r"\bcooling fan\b", r"\bfan blade\b", r"\bexpansion tank\b",
        r"\boverflow tank\b", r"\bradiator hose\b", r"\bexpansion valve\b",
        r"\bair conditioning\b", r"\ba/c\b", r"\bcompressor\b", r"\bcondenser\b",
        r"\bevaporator\b", r"\bblower\b",
    ]),
    ("inyeccion", [
        r"\binjector\b", r"\bfuel pump\b", r"\bfuel rail\b", r"\bthrottle\b",
        r"\bfuel filter\b", r"\bair flow meter\b", r"\bmaf\b", r"\boxygen sensor\b",
        r"\blambda\b", r"\bfuel injector\b", r"\bhigh pressure pump\b",
    ]),
    ("electricidad", [
        r"\balternator\b", r"\bstarter\b", r"\bbattery\b", r"\brelay\b", r"\bfuse\b",
        r"\bwiring\b", r"\bharness\b", r"\bignition coil\b", r"\bspark plug\b",
        r"\bcontrol module\b", r"\becu\b", r"\bheadlight\b", r"\btaillight\b",
        r"\blamp\b", r"\blight\b", r"\bswitch\b", r"\bsensor\b", r"\bhorn\b",
    ]),
    ("suspension", [
        r"\bshock\b", r"\bstrut\b", r"\bspring\b", r"\bcontrol arm\b",
        r"\bball joint\b", r"\bstabilizer\b", r"\bbalance bar\b", r"\bbushing\b",
        r"\bknuckle\b", r"\bwheel bearing\b", r"\bhub\b", r"\bsuspension\b",
    ]),
    ("distribucion", [
        r"\btiming belt\b", r"\btiming chain\b", r"\btiming kit\b", r"\btiming cover\b",
        r"\btiming tensioner\b", r"\bbelt tensioner\b", r"\btensioner assembly\b",
        r"\bidler pulley\b", r"\btensioner pulley\b", r"\bcamshaft gear\b",
        r"\bcamshaft sprocket\b", r"\bcrankshaft gear\b", r"\bcrankshaft sprocket\b",
        r"\bchain guide\b", r"\bchain tensioner\b", r"\bvvt\b", r"\bphaser\b",
        r"\bcamshaft adjuster\b", r"\bvariable valve timing\b", r"\bdistribuci",
    ]),
    ("motor", [
        r"\bengine\b", r"\bcylinder\b", r"\bpiston\b", r"\bcrankshaft\b",
        r"\bcamshaft\b", r"\bvalve\b", r"\boil pump\b", r"\boil pan\b",
        r"\btiming\b", r"\bturbo\b", r"\bconnecting rod\b", r"\bflywheel\b",
        r"\bhead gasket\b", r"\bengine mount\b", r"\bbelt pulley\b",
        r"\bbelt tensioner\b", r"\b(drive|timing|engine|v|poly|fan) belt\b",
        r"\btensioner\b", r"\bintake manifold\b", r"\bexhaust manifold\b",
        r"\bpcv\b", r"\bcylinder head\b", r"\bengine block\b",
    ]),
    ("mantenimiento", [
        r"\bfilter\b", r"\boil\b", r"\bfluid\b", r"\bwiper\b", r"\bwiper blade\b",
    ]),
    ("carroceria", [
        r"\bbumper\b", r"\bfender\b", r"\bdoor\b", r"\bhood\b", r"\bmirror\b",
        r"\bwindshield\b", r"\bgrille\b", r"\bglass\b", r"\bmudguard\b",
        r"\broof\b", r"\bseat\b", r"\bdashboard\b", r"\bseat belt\b",
        r"\bsafety belt\b", r"\btrim panel\b", r"\bguard plate\b",
    ]),
]

_COMPILADOS = [(nombre, [re.compile(p, re.I) for p in patrones]) for nombre, patrones in SISTEMAS]

ALIAS = {
    "motor": "motor", "engine": "motor", "motores": "motor",
    "freno": "frenos", "frenos": "frenos", "brake": "frenos", "brakes": "frenos",
    "suspension": "suspension", "suspensión": "suspension", "amortiguacion": "suspension",
    "direccion": "direccion", "dirección": "direccion", "steering": "direccion",
    "transmision": "transmision", "transmisión": "transmision", "caja": "transmision",
    "diferencial": "diferencial", "differential": "diferencial",
    "refrigeracion": "refrigeracion", "refrigeración": "refrigeracion", "radiador": "refrigeracion",
    "inyeccion": "inyeccion", "inyección": "inyeccion", "fuel": "inyeccion",
    "electricidad": "electricidad", "electrico": "electricidad", "eléctrico": "electricidad",
    "mantenimiento": "mantenimiento", "filtros": "mantenimiento", "filter": "mantenimiento",
    "distribucion": "distribucion", "distribución": "distribucion", "timing": "distribucion",
    "correa": "distribucion", "cadena": "distribucion", "distribucion de motor": "distribucion",
    "carroceria": "carroceria", "carrocería": "carroceria", "body": "carroceria",
    # Grupos del taller
    "bahia de motor": "bahia de motor", "bahía de motor": "bahia de motor",
    "bahia del motor": "bahia de motor", "bahía del motor": "bahia de motor",
    "bahia": "bahia de motor", "engine bay": "bahia de motor",
    "tren motriz": "tren motriz", "tren delantero": "tren motriz",
    "tren": "tren motriz", "drivetrain": "tren motriz",
    # Sistemas nuevos
    "empaques": "empaques", "empaque": "empaques", "juntas": "empaques",
    "soportes": "soportes", "soporte": "soportes", "soportes de motor": "soportes",
    "wiper": "wiper", "limpiaparabrisas": "wiper", "plumillas": "wiper",
    "clima": "clima", "aire acondicionado": "clima", "a/c": "clima", "ac": "clima",
    "escape": "escape", "exhosto": "escape", "exosto": "escape",
    "admision": "admision", "admisión": "admision", "intake": "admision",
    "embrague": "embrague", "clutch": "embrague",
    "palieres": "palieres", "palier": "palieres", "homocinetica": "palieres",
    "homocinética": "palieres", "tripoide": "palieres", "tripode": "palieres",
    "trípode": "palieres", "triceta": "palieres", "cv axle": "palieres",
    "half shaft": "palieres", "homocineticas": "palieres", "caja de cambios": "caja", "gearbox": "caja",
    "eje": "eje", "ejes": "eje",
}

# Grupos con los que trabaja el taller. Un grupo busca todas sus piezas.
GRUPOS = {
    "bahia de motor": [
        "distribucion", "motor", "refrigeracion", "inyeccion", "electricidad",
        "mantenimiento", "empaques", "soportes", "wiper", "clima", "escape",
        "admision",
    ],
    "tren motriz": [
        "transmision", "embrague", "caja", "palieres", "diferencial", "eje",
    ],
}


def normalizar_sistema(texto: str | None) -> str | None:
    if not texto:
        return None
    return ALIAS.get(texto.strip().lower())


def clasificar(descripcion: str | None, numero: str | None = None) -> str:
    """Devuelve el sistema al que pertenece una pieza."""
    texto = f"{descripcion or ''} {numero or ''}"
    for nombre, patrones in _COMPILADOS:
        for p in patrones:
            if p.search(texto):
                return nombre
    return "otros"


def sistemas_disponibles() -> list[str]:
    """Grupos del taller primero, luego los sistemas, luego «otros»."""
    grupos = ["bahia de motor", "tren motriz"]
    return grupos + [n for n, _ in SISTEMAS] + ["otros"]


# Palabras que deben aparecer en el contexto de un resultado web para que
# la pieza corresponda al sistema buscado (español e inglés).
CLAVES = {
    "frenos": ["freno", "frenos", "pastilla", "pastillas", "disco", "discos",
               "brake", "pad", "pads", "disc", "rotor", "caliper", "mordaza"],
    "motor": ["motor", "engine", "cilindro", "cylinder", "piston", "biela",
              "ciguenal", "cigüeñal", "arbol de levas", "camshaft", "valvula",
              "válvula", "valve", "junta", "gasket", "correa", "belt", "bomba de aceite"],
    "transmision": ["transmision", "transmisión", "transmission", "caja", "gearbox",
                    "clutch", "embrague", "cloch", "sincronizado", "palier", "homocinetica"],
    "suspension": ["suspension", "suspensión", "amortiguador", "shock", "strut",
                   "resorte", "spring", "rotula", "rótula", "ball joint", "buje",
                   "bushing", "caucho", "control arm", "bandeja"],
    "direccion": ["direccion", "dirección", "steering", "cremallera", "rack",
                  "terminal", "tie rod", "columna"],
    "refrigeracion": ["radiador", "radiator", "refrigerante", "coolant", "ventilador",
                      "fan", "termostato", "thermostat", "manguera", "hose",
                      "condensador", "condenser", "compresor", "compressor", "a/c", "aire acondicionado"],
    "inyeccion": ["inyector", "inyector", "injector", "bomba de gasolina", "fuel pump",
                  "cuerpo de aceleracion", "throttle", "sensor", "filtro de gasolina"],
    "electricidad": ["alternador", "alternator", "arranque", "starter", "bateria",
                     "batería", "battery", "bobina", "coil", "bujia", "bujía", "spark plug",
                     "faros", "faro", "light", "lampara", "lámpara", "modulo", "módulo"],
    "diferencial": ["diferencial", "differential", "corona", "piñon", "pinion",
                    "cardan", "propeller", "eje trasero"],
    "mantenimiento": ["filtro", "filter", "aceite", "oil", "limpiaparabrisas", "wiper"],
    "distribucion": ["distribucion", "distribución", "correa", "cadena", "timing", "belt",
                     "chain", "tensor", "tensioner", "polea", "pulley", "piñon", "sprocket",
                     "levas", "camshaft", "vvt", "phaser"],
    "carroceria": ["parachoques", "bumper", "guardafango", "fender", "puerta", "door",
                   "capo", "capó", "hood", "espejo", "mirror", "parabrisas", "windshield"],
    "empaques": ["empaque", "empac", "junta", "gasket", "seal", "reten", "sello",
                 "anillo", "oring", "o-ring"],
    "soportes": ["soporte", "base de motor", "mount", "bracket", "taco", "caucho",
                 "guardilla", "cuna"],
    "wiper": ["limpiaparabrisas", "wiper", "plumilla", "brazo", "arm", "linkage",
              "lavaparabrisas", "washer", "nozzle"],
    "clima": ["aire acondicionado", "a/c", "ac", "compresor", "compressor",
              "evaporador", "evaporator", "blower", "condensador", "condenser",
              "deshidratador", "drier", "expansion"],
    "escape": ["escape", "exhaust", "multiple", "manifold", "catalizador",
               "catalytic", "silenciador", "muffler", "exosto", "exhosto"],
    "admision": ["admision", "admisión", "intake", "aceleracion", "throttle",
                 "mariposa", "ralenti", "idle", "flujo de aire", "air flow"],
    "embrague": ["embrague", "clutch", "disco", "prensa", "pressure plate",
                 "collarin", "release bearing", "volante", "flywheel"],
    "palieres": ["palier", "homocinetica", "homocinética", "cv joint", "axle",
                 "fuelle", "boot", "triceta", "tripod", "tripoide", "tripode",
                 "half shaft", "driveshaft", "drive shaft", "cv axle"],
    "caja": ["caja", "gearbox", "transmision", "transmission", "sincronizador",
             "synchronizer", "palanca", "shift", "engranaje", "gear"],
    "eje": ["eje", "axle", "maza", "hub", "rodamiento", "bearing", "buje", "bushing"],
}


def claves(sistema: str | None) -> list[str]:
    """Palabras clave del sistema. Si es un grupo, une las de sus sistemas."""
    if not sistema:
        return []
    norm = normalizar_sistema(sistema) or ""
    if norm in GRUPOS:
        salida: list[str] = []
        for sub in GRUPOS[norm]:
            for c in CLAVES.get(sub, []):
                if c not in salida:
                    salida.append(c)
        return salida
    return CLAVES.get(norm, [])
