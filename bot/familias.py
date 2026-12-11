"""Familias de vehículos que comparten plataforma y motor.

En Venezuela el mismo carro se vendió con varios nombres. Cada familia agrupa
solo los nombres cuyo parentesco está verificado con una fuente, no por parecido
del nombre.

Regla: si no hay evidencia de que comparten mecánica, el modelo va en su propia
familia con nota de "sin verificar". Nunca se mete un modelo en una familia por
aparecer en el título de un listado.
"""

from __future__ import annotations

# clave: nombre canónico -> datos verificados
FAMILIAS = {
    "X1": {
        "motor": "SQR473F 1.3L 16V",
        "plataforma": "A1 (Arauca original) / QQ6 S21",
        "nombres": ["X1", "Arauca", "A1", "QQ6"],
        "nota": "Mismo motor 473 y misma mecánica. Verificado con listados "
                "«Arauca /a1 X1», «Base de motor trasera chery arauca 1.3 x1 qq6», "
                "«Motor 100% nuevo para Chery Arauca, X1 y QQ6» y el catálogo "
                "«Componentes Arauca X1 QQ6».",
        "fuente": "mercadolibre.com.ve, tucarro.com.ve, scribd (Componentes Arauca X1 QQ6)",
    },
    "Arauca S15": {
        "motor": "SQR371 1.0L 12V 3 cilindros",
        "plataforma": "S15 (generación nueva, 2018+)",
        "nombres": ["S15", "Arauca S15"],
        "nota": "NO es el mismo carro que el X1 2010: el S15 es la generación nueva "
                "con motor 1.0 de 3 cilindros. Comparte el nombre «Arauca», no la mecánica.",
        "fuente": "tucarro.com.ve (Chery Arauca S15 Sincrónico 2018), YouTube EmilioMotors",
    },
    "Orinoco": {
        "motor": "4 cilindros (sin código verificado)",
        "plataforma": "sedán 4 puertas, 2013-2016",
        "nombres": ["Orinoco"],
        "nota": "Es un sedán 4 puertas, no el X1 hatchback. Solo comparte piezas "
                "universales (tapas de rin, tornillería). No se le atribuyen los "
                "números del motor 473 sin verificación.",
        "fuente": "tucarro.com.ve, mercadolibre.com.ve, publicaciones 2013-2016",
    },
    "QQ3": {
        "motor": "SQR372 0.8L / SQR472 1.1L",
        "plataforma": "S11",
        "nombres": ["QQ", "QQ3", "S11", "Cowin"],
        "nota": "Familia distinta del X1: no comparte el bloque 473.",
        "fuente": "lusautoexpress.com, drive.place",
    },
    "Tiggo": {
        "motor": "SQR481 1.6L / 2.0L",
        "plataforma": "T11",
        "nombres": ["Tiggo", "Tiggo 3", "Tiggo 5", "Tiggo (T11)"],
        "nota": "Comparte el 481 con el A3 y el A5.",
        "fuente": "catálogo local partsbot.db",
    },
    "Tiggo 7 Pro": {
        "motor": "SQR4T15 1.5T / 1.6T",
        "plataforma": "T1X",
        "nombres": ["Tiggo 7 Pro", "Tiggo 8", "Tiggo 8 Pro", "Tiggo 8 Plus", "Tiggo 8 Max"],
        "nota": "La familia T1X comparte muchos números entre el 7 y el 8.",
        "fuente": "catálogo local partsbot.db",
    },
    "A3": {
        "motor": "SQR481 1.6L / 1.8L",
        "plataforma": "M11",
        "nombres": ["A3", "A5", "Eastar", "Fora"],
        "nota": "Comparte el 481 con el Tiggo.",
        "fuente": "catálogo local partsbot.db",
    },
}

_ALIAS: dict[str, str] = {}
for canon, datos in FAMILIAS.items():
    _ALIAS[canon.upper()] = canon
    for nombre in datos["nombres"]:
        _ALIAS.setdefault(nombre.upper(), canon)


# ---------------------------------------------------------------------------
# Cruce por código de motor
#
# Los repuestos chinos se catalogan por motor, no por modelo. Un número que
# empieza por 473 sirve a todos los carros con SQR473, aunque se llamen distinto.
# Esto es lo que hace que "casi todos los modelos compartan repuestos".
# ---------------------------------------------------------------------------

MOTORES = {
    "SQR473": {
        "cilindrada": "1.3L 16V",
        "modelos": ["X1", "Arauca", "QQ6", "A1", "A5", "M1", "Cowin", "Face"],
        "fuente": "Foro Mundo Chery Venezuela «motor ACTECO-SQR473F (Arauca-QQ6-X1), "
                  "utilizan la misma motorización»; Alibaba «Motor 1.3L SQR473 para "
                  "Chery QQ6 A1 A5 M1 Cowin Arauca»",
    },
    "SQR481": {
        "cilindrada": "1.6L / 1.8L / 2.0L",
        "modelos": ["Tiggo", "Tiggo 3", "Tiggo 5", "A3", "A5", "Eastar", "Fora"],
        "fuente": "catálogo local partsbot.db (compatibilidades Tiggo/A3/A5)",
    },
    "SQR371": {
        "cilindrada": "1.0L 12V 3 cilindros",
        "modelos": ["Arauca S15", "QQ3", "S11"],
        "fuente": "YouTube EmilioMotors «DATA FOR ASSEMBLING THE CHERY ARAUCA, S15, QQ "
                  "ENGINE SQR371 1.0 12v»",
    },
    "SQR472": {
        "cilindrada": "1.1L",
        "modelos": ["QQ3", "S11", "Cowin", "A1"],
        "fuente": "drive.place (QQ6 S21 1.1), lusautoexpress (QQ3 S11)",
    },
    "SQR4T15": {
        "cilindrada": "1.5T / 1.6T",
        "modelos": ["Tiggo 7 Pro", "Tiggo 8", "Tiggo 8 Pro", "Tiggo 8 Plus", "Tiggo 8 Max"],
        "fuente": "catálogo local partsbot.db (familia T1X)",
    },
}


def motor_de_numero(numero: str | None) -> str | None:
    """Deduce el motor por el prefijo del número de parte.

    473H-1007073 -> SQR473 ; 481H-1007070 -> SQR481 ; 371-BJ1005013 -> SQR371.
    """
    if not numero:
        return None
    limpio = numero.strip().upper().replace(" ", "")
    for codigo in ("SQR4T15", "SQR473", "SQR481", "SQR472", "SQR371"):
        clave = codigo.replace("SQR", "")
        if limpio.startswith(clave):
            return codigo
    return None


# ---------------------------------------------------------------------------
# Números con modelos verificados uno por uno
#
# Cuando el número no lleva prefijo de motor (S11, M11, 17AY, A118…) el cruce
# sale de la evidencia encontrada, no del prefijo. Cada entrada se apoya en una
# plataforma concreta, anotada en el comentario.
# ---------------------------------------------------------------------------
NUMERO_MODELOS: dict[str, list[str]] = {
    # --- QQ3 / QQ (S11) ---
    "S11-1005117": ["QQ3 (S11)", "QQ"],          # ML VE x2, Amazon, AliExpress
    "S11-3705100": ["QQ3 (S11)", "QQ"],          # FridayParts (motor 272/372/472)
    "S11-3502170": ["QQ3 (S11)", "QQ"],          # ML VE «Bandas Freno Chery Qq 8v 16v»
    # --- Orinoco 1.8 (plataforma M11) ---
    "M11-100111": ["Orinoco", "A3", "A5"],       # Club Chery VE «base de motor izquierda Orinoco 1.8»
    "CHERY81M-0.75": ["Orinoco"],                # ML VE «Anillos Chery Orinoco 030 - 0.75»
    "A118111210CA": ["Orinoco", "Tiggo (T11)"],  # «polea correa unica chery orinoco tiggo 2.0 tiuna»
    "17AY204003N": ["Orinoco"],                  # ML VE «Chery Orinoco 1.8»
    "93742022": ["Orinoco"],                     # tapa trasera caja ZF4HP16 en Orinoco 1.8
    # --- Arrizo 5 (plataforma J42) ---
    "J42-1001720BC": ["Arrizo 5", "Arrizo 7"],   # geely-auto-parts «soporte de montaje Arrizo 7 5 GX»
    "J42-1601030BA": ["Arrizo 5"],               # kit embrague Arrizo 5 / 5 Pro 1.5L
    "J42-3740150": ["Arrizo 5", "Arrizo 7"],     # Amazon «Arrizo 5, Arrizo 7, Arrizo 7E»
    # --- Tiggo 7 (plataforma T15) ---
    "T15-3605012CA": ["Tiggo 7", "Tiggo 7 Pro"], # AliExpress ECU Tiggo 7 Pro T15-3605012CA
}


def modelos_por_motor(numero: str | None) -> list[str]:
    """Todos los modelos que usan el motor de ese número."""
    if not numero:
        return []
    explicito = NUMERO_MODELOS.get(numero.strip().upper())
    if explicito:
        return list(explicito)
    motor = motor_de_numero(numero)
    if not motor:
        return []
    return list(MOTORES[motor]["modelos"])


def cruce(numero: str | None) -> dict:
    """Ficha de cruce de un número: motor, modelos y fuente."""
    motor = motor_de_numero(numero)
    if not motor:
        return {"motor": "", "modelos": [], "fuente": ""}
    datos = MOTORES[motor]
    return {"motor": motor, "modelos": list(datos["modelos"]), "fuente": datos["fuente"]}



def familia(modelo: str | None) -> str | None:
    """Devuelve la familia canónica de un modelo, o None si no está mapeado."""
    if not modelo:
        return None
    clave = modelo.strip().upper()
    if clave in _ALIAS:
        return _ALIAS[clave]
    # Coincidencia por palabra completa, nunca por subcadena suelta
    for nombre, canon in sorted(_ALIAS.items(), key=lambda kv: -len(kv[0])):
        if nombre and nombre in clave.split():
            return canon
    return None


def hermanos(modelo: str | None) -> list[str]:
    """Modelos que comparten repuestos con el modelo dado (sin incluirlo)."""
    fam = familia(modelo)
    if not fam:
        return []
    propios = {modelo.strip().upper()} if modelo else set()
    return [n for n in FAMILIAS[fam]["nombres"] if n.upper() not in propios]


def comparte(modelo: str | None) -> str:
    """Texto para la columna «Comparte con»."""
    h = hermanos(modelo)
    return ", ".join(h) if h else ""


def ficha(modelo: str | None) -> dict | None:
    fam = familia(modelo)
    if not fam:
        return None
    datos = dict(FAMILIAS[fam])
    datos["familia"] = fam
    return datos
