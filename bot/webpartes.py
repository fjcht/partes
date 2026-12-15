"""Descubrimiento de números de parte por web.

Por qué existe: CassChoice y partsfinds (que es el catálogo público del mismo
proveedor) casi no tienen los números de los carros chinos viejos que se
vendieron en Venezuela. La antigüedad del parque hace que la única fuente con
esos números sea la web abierta: Mercado Libre, casas de repuesto venezolanas,
AliExpress, Alibaba, Made-in-China, Freewai y los catálogos de los fabricantes.

Este módulo hace el trabajo en el orden correcto:

  1. Arma consultas con el NOMBRE de la pieza (no con el nombre del sistema),
     porque así buscan los listados: «bomba de agua chery x1».
  2. Busca en el motor web y abre los resultados.
  3. Extrae candidatos a número de parte y descarta ruido (teléfonos, precios,
     años, códigos de pedido).
  4. Agrupa por número y junta nombre, años, modelos, fuentes y URLs.
  5. Exporta la tabla que se usa en el mostrador y en el bulk de CassChoice.

Uso:
    python webpartes.py --marca CHERY --modelo X1 --anio 2010 --sistema refrigeracion
    python webpartes.py --marca CHERY --modelo Tiggo --sistema distribucion --excel salida.xlsx
    python webpartes.py --marca JAC --modelo "Arena" --sistema frenos --paginas 8
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import web as capa_web
from sistemas import GRUPOS, normalizar_sistema

# ---------------------------------------------------------------------------
# Nombres concretos de pieza por sistema
#
# Se busca por pieza, no por sistema: «distribucion» no aparece en ningún
# listado, «correa de distribucion» sí.
# ---------------------------------------------------------------------------
SISTEMA_PIEZAS = {
    # ---------------------------------------------------------------- Bahía del motor
    "distribucion": [
        "correa de distribucion", "correa de motor", "tensor de distribucion",
        "tensor de correa", "polea tensora de distribucion", "polea de correa",
        "polea de correa unica", "kit de distribucion", "cadena de distribucion",
        "engranaje de distribucion", "regulador del arbol de levas",
        "valvula reguladora del arbol de levas",
    ],
    "motor": [
        "culata", "junta de culata", "empaque de culata", "piston",
        "anillos de piston", "juego de anillos de piston", "metales de biela",
        "metales de bancada", "bomba de aceite", "bomba de agua",
        "reten de ciguenal", "reten trasero de ciguenal", "reten de arbol de levas",
        "valvula de admision", "valvula de escape", "empaque de valvula",
        "juego de empaques de motor", "empaque de tapa de valvulas",
        "multiple de escape", "multiple de admision", "base de motor",
        "soporte de motor", "cuna de motor", "tapa de distribucion",
    ],
    "refrigeracion": [
        "bomba de agua", "radiador", "termostato", "electroventilador",
        "manguera de radiador", "tubo de agua", "tanque de expansion",
        "condensador", "evaporador de aire acondicionado", "blower",
        "motor de blower", "valvula de expansion",
    ],
    "inyeccion": [
        "inyector", "bomba de gasolina", "cuerpo de aceleracion",
        "cuerpo de mariposa", "filtro de gasolina", "sensor de oxigeno",
        "sensor de flujo de aire", "riel de inyectores", "bomba de alta presion",
    ],
    "electricidad": [
        "alternador", "arranque", "bobina de encendido", "bujia",
        "sensor de ciguenal", "sensor de posicion del ciguenal",
        "sensor de arbol de levas", "sensor de temperatura",
        "unidad de control del motor", "ecu", "modulo de encendido",
        "cable de bujia", "fusible", "rele",
    ],
    "mantenimiento": [
        "filtro de aceite", "filtro de aire", "filtro de cabina",
        "filtro de gasolina", "separador de aceite y gas",
    ],
    "empaques": [
        "empaque de culata", "junta de culata", "empaque de tapa de valvulas",
        "empaque de carter", "empaque de multiple", "empaque de bomba de agua",
        "empaque de termostato", "juego de empaques de motor", "anillo de goma",
        "empaque de valvula", "reten de aceite",
    ],
    "soportes": [
        "soporte de motor", "base de motor", "caucho de soporte de motor",
        "soporte de caja", "soporte de transmision", "taco de motor",
        "guardilla inferior de motor", "tapa superior de motor",
    ],
    "wiper": [
        "plumilla limpiaparabrisas", "brazo de limpiaparabrisas",
        "motor de limpiaparabrisas", "varillaje de limpiaparabrisas",
        "boquilla lavaparabrisas", "deposito de limpiaparabrisas",
        "bomba de limpiaparabrisas",
    ],
    "clima": [
        "compresor de aire acondicionado", "condensador",
        "evaporador de aire acondicionado", "filtro deshidratador",
        "valvula de expansion", "blower", "motor de blower",
        "resistencia de blower",
    ],
    "escape": [
        "multiple de escape", "catalizador", "silenciador", "tubo de escape",
        "sensor de oxigeno", "empaque de escape",
    ],
    "admision": [
        "multiple de admision", "cuerpo de aceleracion", "cuerpo de mariposa",
        "sensor de flujo de aire", "filtro de aire", "manguera de admision",
        "valvula de ralenti", "valvula iac",
    ],
    # ---------------------------------------------------------------- Tren motriz
    "transmision": [
        "palier", "junta homocinetica", "homocinetica", "arbol de transmision",
        "flecha de transmision", "kit de embrague", "disco de embrague",
        "prensa de embrague", "collarin", "cable de embrague",
        "sincronizador", "anillo sincronizador", "palanca de cambios",
        "tapa trasera de transmision", "aceite de caja", "filtro de caja",
        "sensor de transmision", "buje de transmision",
    ],
    "embrague": [
        "kit de embrague", "disco de embrague", "prensa de embrague",
        "collarin", "cable de embrague", "cilindro de embrague",
        "bomba de embrague", "volante de motor",
    ],
    "caja": [
        "sincronizador", "anillo sincronizador", "palanca de cambios",
        "tapa trasera de transmision", "aceite de caja", "filtro de caja",
        "sensor de transmision", "buje de transmision", "engranaje de caja",
    ],
    "palieres": [
        # Como se dice en Venezuela
        "tripoide", "tripode", "triceta", "palier",
        # Como se dice en el resto de Latinoamérica y España
        "junta homocinetica", "homocinetica", "fuelle de homocinetica",
        "flecha de transmision", "arbol de transmision",
        "rodamiento de palier", "reten de palier",
        # En inglés: los catálogos chinos publican así
        "cv axle", "cv joint", "half shaft", "driveshaft", "drive shaft",
        "axle shaft", "tripod joint", "cv boot kit",
    ],
    "diferencial": [
        "diferencial", "corona y pinon", "cardan", "eje trasero",
        "cruz de cardan", "reten de diferencial", "aceite de diferencial",
        "sensor de diferencial",
    ],
    "eje": [
        "eje trasero", "eje delantero", "maza de rueda", "rodamiento de rueda",
        "buje de eje", "reten de eje",
    ],
    # ---------------------------------------------------------------- Otros
    "frenos": [
        "pastillas de freno", "discos de freno", "caliper", "bomba de freno",
        "cilindro maestro de freno", "zapatas de freno", "manguera de freno",
        "sensor abs", "cable de freno de mano",
    ],
    "suspension": [
        "amortiguador delantero", "amortiguador trasero", "rotula",
        "brazo de control", "buje de suspension", "maza de rueda",
        "rodamiento de rueda", "resorte", "barra estabilizadora",
        "eslabon estabilizador", "tope de suspension",
    ],
    "direccion": [
        "terminal de direccion", "cremallera de direccion", "barra de direccion",
        "bomba de direccion hidraulica", "columna de direccion",
        "fuelle de cremallera",
    ],
    "carroceria": [
        "parachoques delantero", "guardafango", "espejo retrovisor",
        "faro delantero", "faro trasero", "capo", "puerta", "parabrisas",
        "rejilla", "mascarilla",
    ],
}

# Grupos con los que trabaja el taller. Un grupo busca todas sus piezas.
# Se definen en sistemas.py para que claves() y el servidor los vean igual.

# Sitios donde de verdad aparecen números de carros chinos en Venezuela
SITIOS = [
    "mercadolibre.com.ve",
    "autopartsjr.com.ve",
    "aliexpress.com",
    "alibaba.com",
    "made-in-china.com",
    "freewai.com",
    "partsfinds.com",
    "amazon.com",
    "ebay.com",
]

RUIDO = {
    "HTTP", "HTTPS", "HTML", "JAVASCRIPT", "WINDOWS", "ANDROID", "IPHONE",
    "WHATSAPP", "MERCADOLIBRE", "MERCADO", "ENVIO", "GRATIS", "CUOTAS",
    "DESCUENTO", "OFERTA", "ORIGINAL", "GARANTIA", "DELANTERO", "TRASERO",
    "USD", "BS", "IVA", "RIF", "CEDULA",
}

PATRON_NUMERO = re.compile(
    r"\b(?=[A-Z0-9\-]{6,24}\b)(?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{4,22}[A-Z0-9]\b"
)
ANIO = re.compile(r"\b(19[89]\d|20[0-3]\d)\b")
ANIO_RANGO = re.compile(r"^(19|20)\d{2}[-–—](19|20)\d{2}$")

# Teléfonos venezolanos: 0412-1234567, 04163904175, 0243-2368413, +58...
TELEFONO = re.compile(
    r"^(?:\+?58)?0?\d{3}[- ]?\d{7}$|^0\d{10}$|^\+?58\d{9,11}$"
)

# Identificadores de publicación de Mercado Libre, no números de parte
PUBLICACION = re.compile(r"^ML[VU]-?\d{6,}$", re.I)

# Contexto que delata una ficha de contacto y no una pieza
CONTEXTO_RUIDO = re.compile(
    r"tel[eé]fono|whatsapp|ll[aá]menos|cont[aá]cto|direcci[oó]n|avenida|"
    r"calle|diagonal|horario|fundaci[oó]n|instagram|facebook|rif|"
    r"c[eé]dula|sucursal|env[ií]o a todo|formas de pago|"
    r"soy nuevo|ingresa a tu cuenta|trace-id|cupones|compra protegida",
    re.I,
)

# Otra marca en el mismo contexto = tabla de equivalencias, no aplicación
OTRA_MARCA = re.compile(
    r"\b(suzuki|hyundai|chevrolet|toyota|nissan|kia|mitsubishi|honda|ford|"
    r"volkswagen|peugeot|renault|fiat|dodge|jeep|kubota|yanmar|perkins|"
    r"cummins|isuzu|mazda|subaru|daewoo|bmw|mercedes|audi)\b",
    re.I,
)

# Modelos que se reconocen en el texto de un listado
MODELOS = [
    "X1", "Arauca", "QQ3", "QQ6", "QQ", "A1", "A3", "A5", "A15", "A13",
    "Cowin", "Face", "M1", "Orinoco", "Tiggo", "Tiggo 3", "Tiggo 5",
    "Tiggo 7", "Tiggo 7 Pro", "Tiggo 8", "Tiggo 8 Pro", "Tiggo 4",
    "Arrizo 5", "Arrizo 7", "Arrizo 8", "Eastar", "Fora", "Amulet",
    "Arena", "La Venezolana", "S2", "S3", "S5", "T6", "T8", "J4", "J5",
    "Alsvin", "CS35", "CS55", "CS75", "CS15", "Hunter", "Star",
    "Haval H6", "Haval H2", "Haval Jolion", "Poer", "Wingle", "Tank 300",
    "Coolray", "Emgrand", "X70", "X90", "Dashing", "Traveler",
    "MG ZS", "MG 5", "MG 3", "MG HS", "T60", "T70", "V80",
]


def _sin_acentos(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def _es_ruido(numero: str) -> bool:
    """Descarta teléfonos, precios, años y códigos de pedido."""
    num = numero.strip("-").upper()
    if not num or num in RUIDO:
        return True
    if ANIO_RANGO.match(num):
        return True
    if TELEFONO.match(num):
        return True
    if PUBLICACION.match(num):
        return True
    # «TITANIUMTELEFONOS0212»: el número trae la palabra teléfono pegada
    if re.search(r"TEL[EÉ]?F?O?N?O?S?\d*$", num) and "TEL" in num:
        return True
    # Precios con moneda pegada: USD187, EUR45, Bs1200
    if re.match(r"^(USD|EUR|BS|VES|CNY|RMB)\d", num):
        return True
    digitos = sum(c.isdigit() for c in num)
    letras = sum(c.isalpha() for c in num)
    if digitos < 3:
        return True
    # Todo numérico y corto, sin guiones: teléfono, precio o código interno
    if letras == 0 and "-" not in num and len(num) < 8:
        return True
    # Todo numérico, largo y sin guiones: teléfono internacional o de pedido.
    # Con guiones sí puede ser número de parte (4731-1-1307010).
    if letras == 0 and "-" not in num and len(num) > 9:
        return True
    # Precio con decimales (4.99) ya no pasa el patrón, pero por si acaso
    if re.fullmatch(r"\d+[.,]\d+", num):
        return True
    return False


def _anios(texto: str) -> str:
    """Años del vehículo, no la fecha de publicación del aviso.

    Los listados de Mercado Libre y Facebook traen «29 nov. 2026» o «hace 2
    días»; ese año no es del carro. Se descarta el año en curso y los futuros.
    """
    from datetime import date

    tope = date.today().year - 1
    anios = sorted({int(a) for a in ANIO.findall(texto or "") if int(a) <= tope})
    if not anios:
        return ""
    if len(anios) == 1:
        return str(anios[0])
    return f"{anios[0]}-{anios[-1]}"


def _modelos(texto: str, marca: str | None) -> list[str]:
    bajo = _sin_acentos(texto)
    vistos: list[str] = []
    for m in sorted(MODELOS, key=len, reverse=True):
        if _sin_acentos(m) in bajo and m not in vistos:
            vistos.append(m)
    return vistos


@dataclass
class Numero:
    numero: str
    nombre: str = ""
    sistema: str = ""
    anios: str = ""
    modelos: list[str] = field(default_factory=list)
    fuentes: set[str] = field(default_factory=set)
    urls: list[str] = field(default_factory=list)
    contextos: list[str] = field(default_factory=list)
    veces: int = 0
    en_casschoice: bool = False
    precio_usd: float | None = None
    con_marca: bool = False
    cruce: bool = False
    anios_barrido: set[int] = field(default_factory=set)
    visto_ocr: bool = False

    @property
    def fuerza(self) -> int:
        """Cuántos sitios independientes lo publican."""
        return len(self.fuentes)

    def fila(self) -> dict:
        barrido = sorted(self.anios_barrido)
        return {
            "numero": self.numero,
            "nombre": self.nombre,
            "sistema": self.sistema,
            "anios": self.anios,
            "modelos": ", ".join(self.modelos),
            "sitios": self.fuerza,
            "fuentes": ", ".join(sorted(self.fuentes)),
            "en_casschoice": "sí" if self.en_casschoice else "no",
            "precio_usd": self.precio_usd if self.precio_usd is not None else "",
            "url": self.urls[0] if self.urls else "",
            "anios_barrido": barrido,
            "repite": "sí" if len(barrido) >= 2 else "no",
        }


def _consultas(marca: str, modelo: str | None, anio: int | None,
               pieza: str) -> list[str]:
    base = " ".join(x for x in [marca, modelo, str(anio) if anio else ""] if x)
    return [
        f"{base} {pieza}".strip(),
        f"{base} {pieza} numero de parte".strip(),
        f"{base} {pieza} part number OEM".strip(),
    ]


def _consultas_barrido(marca: str, modelo: str | None, anio: int,
                       pieza: str) -> list[str]:
    """Consultas para el barrido por años.

    Solo dos por año: la tercera («part number OEM») traía catálogos de otras
    marcas y multiplicaba las consultas sin aportar números nuevos.
    """
    base = " ".join(x for x in [marca, modelo, str(anio)] if x)
    return [
        f"{base} {pieza}".strip(),
        f"{base} {pieza} numero de parte".strip(),
    ]


CACHE = Path(__file__).resolve().parent / "datos" / "web_cache.json"


def _cache_cargar() -> dict:
    try:
        import json
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _cache_guardar(cache: dict) -> None:
    try:
        import json
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _buscar_cacheado(consulta: str, cache: dict, intentos: int = 3,
                     motor: str = "google", perfil: str | None = "auto",
                     visible: bool = False, espera: int = 180) -> list[dict]:
    """Busca con caché en disco y reintentos.

    motor="google" usa tu Chrome real (Playwright) con tu perfil: es el único
    que sirve para carros chinos viejos, porque los listados venezolanos
    publican el número en la ficha. motor="ddg" queda como respaldo.
    """
    if consulta in cache:
        return cache[consulta]
    for intento in range(intentos):
        if motor == "google":
            import google as motor_google
            try:
                filas = [r.fila() for r in motor_google.buscar(
                    consulta, limite=10, perfil=perfil, visible=visible,
                    espera=espera)]
            except motor_google.Captcha:
                # No tiene sentido reintentar: el captcha no se resuelve solo
                raise
            except motor_google.PerfilOcupado:
                raise
        else:
            filas = capa_web.buscar_motor(consulta, limite=8)
        if filas:
            cache[consulta] = filas
            return filas
        time.sleep(4 * (intento + 1))
    return []


def buscar(marca: str, modelo: str | None = None, anio: int | None = None,
           sistema: str | None = None, paginas: int = 6,
           pausa: float = 0.4, sitios: list[str] | None = None,
           progreso=None, motor: str = "google",
           perfil: str | None = "auto", visible: bool = False,
           anios_barrido: list[int] | None = None,
           ojos: bool = False, espera: int = 180) -> list[Numero]:
    """Busca números de parte en la web para un vehículo y un sistema.

    Si se pasa `anios_barrido`, se repite la búsqueda por cada año y se anota
    en qué años apareció cada número. Así se ve si un número sirve a todo el
    rango o solo a un año.
    """
    sistema_norm = normalizar_sistema(sistema) or (sistema or "").strip().lower()
    if sistema_norm in GRUPOS:
        piezas = []
        for sub in GRUPOS[sistema_norm]:
            for p in SISTEMA_PIEZAS.get(sub, []):
                if p not in piezas:
                    piezas.append(p)
    else:
        piezas = SISTEMA_PIEZAS.get(sistema_norm) or [sistema_norm or "repuesto"]
    sitios = sitios if sitios is not None else SITIOS

    # Un año suelto o un rango de años
    barrido = list(anios_barrido) if anios_barrido else ([anio] if anio else [None])

    acumulado: dict[str, Numero] = {}
    vistos_url: set[str] = set()
    leidos_ocr: set[str] = set()
    cache = _cache_cargar()

    for pieza in piezas:
        urls_pieza = 0
        for anio_actual in barrido:
            consultas = (_consultas_barrido(marca, modelo, anio_actual, pieza)
                         if anio_actual else _consultas(marca, modelo, None, pieza))
            for consulta in consultas:
                resultados = _buscar_cacheado(consulta, cache, motor=motor,
                                              perfil=perfil, visible=visible,
                                              espera=espera)
                if os.environ.get("BOT_DEBUG_WEB"):
                    print(f"  [debug] consulta={consulta!r} "
                          f"resultados={len(resultados)}", flush=True)
                for r in resultados:
                    if r["url"] in vistos_url:
                        continue
                    vistos_url.add(r["url"])
                    urls_pieza += 1
                    if progreso:
                        etiqueta = f"{pieza} {anio_actual}" if anio_actual else pieza
                        progreso(etiqueta, len(acumulado), r["url"])
                    candidatos = capa_web.extraer_numeros(
                        f"{r['titulo']} {r.get('snippet') or r.get('texto') or ''}",
                        limite=10)
                    try:
                        cuerpo = capa_web._texto_plano(capa_web._pedir(r["url"]))
                        candidatos += capa_web.extraer_numeros(cuerpo, limite=12)
                    except Exception:
                        pass
                    # Ojos: leer los números que están dentro de las fotos
                    if ojos and urls_pieza <= 3:
                        try:
                            import ojos as _ojos
                            for lec in _ojos.leer_pagina(r["url"], limite=4):
                                candidatos.append((lec.numero, lec.texto_ocr[:200]))
                                leidos_ocr.add(lec.numero)
                        except Exception:
                            pass
                    for num, ctx in candidatos:
                        if _es_ruido(num) or CONTEXTO_RUIDO.search(ctx):
                            continue
                        texto = f"{r['titulo']} {ctx}"
                        bajo = _sin_acentos(texto)
                        con_marca = (_sin_acentos(marca) in bajo
                                     or bool(_modelos(texto, marca)))
                        item = acumulado.get(num.replace("-", "").replace(" ", ""))
                        if item is None:
                            item = acumulado[num.replace("-", "").replace(" ", "")] = Numero(
                                numero=num, sistema=sistema_norm)
                        item.veces += 1
                        item.con_marca = item.con_marca or con_marca
                        item.cruce = item.cruce or bool(OTRA_MARCA.search(texto))
                        item.visto_ocr = item.visto_ocr or (num in leidos_ocr)
                        item.fuentes.add(capa_web._fuente(r["url"]))
                        if anio_actual:
                            item.anios_barrido.add(anio_actual)
                        if r["url"] not in item.urls:
                            item.urls.append(r["url"])
                        if len(item.contextos) < 5:
                            item.contextos.append(ctx[:200])
                        if not item.anios:
                            item.anios = _anios(texto)
                        for m in _modelos(texto, marca):
                            if m not in item.modelos:
                                item.modelos.append(m)
                    if urls_pieza >= paginas * 8:
                        break
                time.sleep(pausa)
                if urls_pieza >= paginas * 8:
                    break
            if urls_pieza >= paginas * 8:
                break

    # Nombre: se toma del contexto que traiga la pieza buscada
    _cache_guardar(cache)
    for item in acumulado.values():
        item.nombre = _nombre(item, piezas)

    # Un número sin nombre reconocible o sin la marca al lado es ruido,
    # salvo que los ojos lo hayan leído en una foto de la página buscada.
    if os.environ.get("BOT_DEBUG_WEB"):
        print(f"  [debug] candidatos antes del filtro: {len(acumulado)}",
              flush=True)
        for i in acumulado.values():
            print(f"  [debug] {i.numero:16} nombre={i.nombre!r} "
                  f"con_marca={i.con_marca} fuerza={i.fuerza} "
                  f"veces={i.veces} ocr={i.visto_ocr}", flush=True)
    salida = [i for i in acumulado.values()
              if (i.nombre and i.con_marca) or i.fuerza >= 2 or i.visto_ocr]
    salida.sort(key=lambda i: (i.cruce, -i.fuerza, -i.veces, i.numero))
    return salida


def _nombre(item: Numero, piezas: list[str]) -> str:
    """Saca el nombre de la pieza del contexto donde apareció el número.

    Solo vale si el contexto nombra la pieza buscada. El respaldo por texto
    libre llenaba la lista de «Soy nuevo, ingresa a tu cuenta» y similares.
    """
    from nombres import traducir

    for ctx in item.contextos:
        bajo = _sin_acentos(ctx)
        for pieza in piezas:
            if _sin_acentos(pieza) in bajo:
                return traducir(pieza).capitalize()
    # Los listados abrevian: «Correa S12 3701315 (4pk684)» no dice «correa de
    # motor». Se acepta si aparece el sustantivo principal de la pieza y la
    # marca ya está en el contexto, que es lo que exige el filtro final.
    for ctx in item.contextos:
        bajo = _sin_acentos(ctx)
        for pieza in piezas:
            cabeza = _sin_acentos(pieza).split()
            if cabeza and len(cabeza[0]) >= 4 and cabeza[0] in bajo:
                return traducir(pieza).capitalize()
    # Sin nombre en el texto pero publicado en varios sitios o leído por OCR:
    # se etiqueta con la pieza buscada, que es la que se estaba consultando.
    if (item.fuerza >= 2 or item.visto_ocr) and piezas:
        return traducir(piezas[0]).capitalize()
    return ""


def verificar(hallazgos: list[Numero], cliente) -> None:
    """Marca cuáles existen hoy en CassChoice (los pocos que quedan)."""
    if not hallazgos:
        return
    try:
        vivo = cliente.query_commodity([h.numero for h in hallazgos])
    except Exception:
        return
    from cass import precio_usd
    for h in hallazgos:
        fila = vivo.get(h.numero) or vivo.get(h.numero.upper())
        if not fila:
            continue
        h.en_casschoice = True
        for prod in fila.get("products") or []:
            p = precio_usd(prod)
            if p is not None:
                h.precio_usd = p
                break


def exportar(items: list[Numero], destino: Path | str, marca: str,
             modelo: str | None, anio: int | None, sistema: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Numeros"

    titulos = ["Número de parte", "Nombre de la pieza", "Sistema", "Años",
               "Modelos que la usan", "Sitios", "Fuentes", "En CassChoice",
               "Precio USD", "Años barridos", "Repite", "URL"]
    anchos = [24, 40, 14, 12, 46, 8, 44, 13, 11, 22, 9, 60]
    ws.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"

    for item in items:
        f = item.fila()
        ws.append([f["numero"], f["nombre"], f["sistema"], f["anios"],
                   f["modelos"], f["sitios"], f["fuentes"], f["en_casschoice"],
                   f["precio_usd"], ", ".join(str(a) for a in f["anios_barrido"]),
                   f["repite"], f["url"]])

    info = wb.create_sheet("Ficha")
    info.append(["Dato", "Valor"])
    for c in info[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    info.column_dimensions["A"].width = 26
    info.column_dimensions["B"].width = 60
    for k, v in [("Marca", marca), ("Modelo", modelo or "todos"),
                 ("Año", anio or "todos"), ("Sistema", sistema),
                 ("Números encontrados", len(items)),
                 ("En 2+ sitios", sum(1 for i in items if i.fuerza >= 2)),
                 ("En CassChoice", sum(1 for i in items if i.en_casschoice))]:
        info.append([k, v])

    wb.save(destino)
    return destino


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        description="Busca números de parte reales en la web (para carros que "
                    "CassChoice y partsfinds ya no listan)")
    ap.add_argument("--marca", required=True)
    ap.add_argument("--modelo")
    ap.add_argument("--anio", type=int)
    ap.add_argument("--sistema", required=True)
    ap.add_argument("--paginas", type=int, default=6)
    ap.add_argument("--desde", type=int,
                    help="primer año a barrer (por defecto, el de cobertura.py)")
    ap.add_argument("--hasta", type=int,
                    help="último año a barrer (por defecto, el de cobertura.py)")
    ap.add_argument("--paso", type=int, default=3,
                    help="cada cuántos años barrer (3 = 2007, 2010, 2013...)")
    ap.add_argument("--sin-barrido", action="store_true",
                    help="no barrer años: una sola búsqueda sin año")
    ap.add_argument("--motor", choices=["google", "ddg"], default="google",
                    help="google = tu Chrome real (recomendado); ddg = respaldo")
    ap.add_argument("--perfil", default="auto",
                    help="auto = tu perfil de Chrome; ruta a User Data; 'propio' = perfil del bot")
    ap.add_argument("--visible", action="store_true",
                    help="mostrar el navegador (para resolver un captcha de Google)")
    ap.add_argument("--ojos", action="store_true",
                    help="leer también los números que están dentro de las imágenes (OCR)")
    ap.add_argument("--excel")
    ap.add_argument("--verificar", action="store_true",
                    help="marcar los que todavía existan en CassChoice")
    args = ap.parse_args()

    def progreso(pieza, n, url):
        print(f"  [{n:3}] {pieza:28} {url[:70]}", flush=True)

    # Rango de años: el que pida el usuario o el de cobertura.py
    import cobertura
    anios_barrido: list[int] = []
    if not args.sin_barrido:
        if args.desde or args.hasta:
            desde = args.desde or args.anio or 2005
            hasta = args.hasta or args.anio or 2024
            anios_barrido = list(range(desde, hasta + 1, max(1, args.paso)))
            if anios_barrido and anios_barrido[-1] != hasta:
                anios_barrido.append(hasta)
        else:
            anios_barrido = cobertura.anios(args.marca, args.modelo,
                                            paso=max(1, args.paso))
        if args.anio and args.anio not in anios_barrido:
            anios_barrido.append(args.anio)

    ficha = cobertura.ficha(args.marca, args.modelo)
    print(f"\n{args.marca} {args.modelo or ''} · {args.sistema}")
    if ficha.get("conocido"):
        print(f"  años en Venezuela: {ficha['desde']}-{ficha['hasta']} "
              f"({ficha['fuente'][:50]})")
    else:
        print(f"  {ficha['nota'][:100]}")
    if anios_barrido:
        print(f"  barrido: {anios_barrido[0]}-{anios_barrido[-1]} "
              f"({len(anios_barrido)} años, paso {args.paso})")
    print()

    items = buscar(args.marca, args.modelo, args.anio, args.sistema,
                   paginas=args.paginas, progreso=progreso,
                   motor=args.motor, perfil=args.perfil, visible=args.visible,
                   anios_barrido=anios_barrido or None, ojos=args.ojos)

    if args.verificar:
        from nucleo import PartsBot
        verificar(items, PartsBot().cass)

    if not items:
        print("Sin números. Prueba con --paginas más alto o el nombre de la pieza.")
        return 1

    print(f"\n{len(items)} número(s)\n")
    ancho = max(len(i.numero) for i in items)
    for i in items:
        barrido = ",".join(str(a) for a in sorted(i.anios_barrido))
        print(f"  {i.numero:<{ancho}}  {i.nombre[:30]:30} "
              f"{i.anios:10} sitios={i.fuerza}  "
              f"{', '.join(i.modelos)[:34]:34} {barrido}")

    if args.excel:
        destino = exportar(items, args.excel, args.marca, args.modelo,
                           args.anio, args.sistema)
        print(f"\nExcel: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
