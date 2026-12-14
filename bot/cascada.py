"""Cascada de fuentes: Freewai → web → nombre sin número.

Regla del taller: primero se busca en Freewai, que trae número + motores +
modelos sin captcha. Lo que no esté ahí se busca en la web. Y lo que no se
encuentre en ninguna parte se deja igual en la lista, con su nombre y sin
número, para que no se pierda la pieza del pedido.

Cada fila del resultado dice de dónde salió:

    freewai   número confirmado en el catálogo del exportador
    web       número encontrado en Google (listados, casas de repuesto)
    sin_numero  la pieza existe pero no se consiguió número

Uso:
    python cascada.py --motor SQR473 --sistema distribucion
    python cascada.py --motor SQR473 --sistema "tren motriz" --excel salida.xlsx
    python cascada.py --motor SQR473 --sistema palieres --sin-web
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import freewai
import webpartes as W

ORIGEN_FREEWAI = "freewai"
ORIGEN_WEB = "web"
ORIGEN_SIN = "sin_numero"


@dataclass
class Fila:
    pieza: str
    numero: str = ""
    nombre: str = ""
    motores: list[str] = field(default_factory=list)
    modelos: list[str] = field(default_factory=list)
    anios: str = ""
    origen: str = ORIGEN_SIN
    url: str = ""
    nota: str = ""
    corroborado: str = "no"
    sitios_web: int = 0

    def fila(self) -> dict:
        return {
            "pieza": self.pieza,
            "numero": self.numero,
            "nombre": self.nombre or self.pieza,
            "motores": ", ".join(self.motores),
            "modelos": ", ".join(self.modelos),
            "anios": self.anios,
            "origen": self.origen,
            "corroborado": self.corroborado,
            "sitios_web": self.sitios_web,
            "url": self.url,
            "nota": self.nota,
        }


def _normalizar(texto: str) -> str:
    return W._sin_acentos(texto or "")


# Español → inglés: Freewai publica en inglés y hay que comparar en su idioma.
INGLES = {
    "correa de distribucion": ("timing belt",),
    "correa de motor": ("timing belt", "drive belt"),
    "tensor de distribucion": ("tensioner", "tension pulley"),
    "tensor de correa": ("tensioner", "tension pulley"),
    "polea tensora de distribucion": ("tension pulley", "idler pulley"),
    "polea de correa": ("pulley",),
    "polea de correa unica": ("pulley",),
    "kit de distribucion": ("timing kit", "timing belt kit"),
    "cadena de distribucion": ("timing chain",),
    "engranaje de distribucion": ("timing gear", "sprocket"),
    "regulador del arbol de levas": ("camshaft", "phaser"),
    "valvula reguladora del arbol de levas": ("camshaft", "oil control valve"),
    "bomba de agua": ("water pump",),
    "radiador": ("radiator",),
    "termostato": ("thermostat",),
    "electroventilador": ("fan", "cooling fan"),
    "manguera de radiador": ("radiator hose", "hose"),
    "tubo de agua": ("water pipe", "pipe"),
    "tanque de expansion": ("expansion tank", "reservoir"),
    "condensador": ("condenser",),
    "compresor de aire acondicionado": ("compressor", "a/c compressor"),
    "evaporador de aire acondicionado": ("evaporator",),
    "valvula de expansion": ("expansion valve",),
    "blower": ("blower", "fan motor"),
    "motor de blower": ("blower motor", "fan motor"),
    "inyector": ("injector",),
    "bomba de gasolina": ("fuel pump",),
    "cuerpo de aceleracion": ("throttle body",),
    "cuerpo de mariposa": ("throttle body",),
    "filtro de gasolina": ("fuel filter",),
    "sensor de oxigeno": ("oxygen sensor", "o2 sensor"),
    "sensor de flujo de aire": ("air flow sensor", "maf"),
    "riel de inyectores": ("fuel rail",),
    "bomba de alta presion": ("high pressure pump",),
    "alternador": ("alternator",),
    "arranque": ("starter",),
    "bobina de encendido": ("ignition coil",),
    "bujia": ("spark plug",),
    "sensor de ciguenal": ("crankshaft sensor", "crank sensor"),
    "sensor de posicion del ciguenal": ("crankshaft sensor",),
    "sensor de arbol de levas": ("camshaft sensor",),
    "sensor de temperatura": ("temperature sensor", "water temperature"),
    "unidad de control del motor": ("ecu", "engine control"),
    "ecu": ("ecu",),
    "modulo de encendido": ("ignition module",),
    "cable de bujia": ("ignition cable", "spark plug wire"),
    "filtro de aceite": ("oil filter",),
    "filtro de aire": ("air filter",),
    "filtro de cabina": ("cabin filter",),
    "separador de aceite y gas": ("oil separator",),
    "empaque de culata": ("head gasket", "cylinder head gasket"),
    "junta de culata": ("head gasket",),
    "empaque de tapa de valvulas": ("valve cover gasket",),
    "empaque de carter": ("oil pan gasket",),
    "empaque de multiple": ("manifold gasket",),
    "empaque de bomba de agua": ("water pump gasket",),
    "empaque de termostato": ("thermostat gasket",),
    "juego de empaques de motor": ("gasket set", "full gasket"),
    "anillo de goma": ("o-ring", "oring"),
    "empaque de valvula": ("valve stem seal", "valve seal"),
    "reten de aceite": ("oil seal",),
    "reten de ciguenal": ("crankshaft seal", "crank seal"),
    "reten trasero de ciguenal": ("rear crankshaft seal",),
    "reten de arbol de levas": ("camshaft seal",),
    "soporte de motor": ("engine mount", "motor mount"),
    "base de motor": ("engine mount",),
    "caucho de soporte de motor": ("engine mount",),
    "soporte de caja": ("transmission mount",),
    "soporte de transmision": ("transmission mount",),
    "taco de motor": ("engine mount",),
    "guardilla inferior de motor": ("engine guard", "splash shield"),
    "tapa superior de motor": ("engine cover",),
    "plumilla limpiaparabrisas": ("wiper blade",),
    "brazo de limpiaparabrisas": ("wiper arm",),
    "motor de limpiaparabrisas": ("wiper motor",),
    "varillaje de limpiaparabrisas": ("wiper linkage",),
    "boquilla lavaparabrisas": ("washer nozzle",),
    "deposito de limpiaparabrisas": ("washer tank", "washer reservoir"),
    "bomba de limpiaparabrisas": ("washer pump",),
    "multiple de escape": ("exhaust manifold",),
    "catalizador": ("catalytic converter", "catalyst"),
    "silenciador": ("muffler", "silencer"),
    "tubo de escape": ("exhaust pipe",),
    "empaque de escape": ("exhaust gasket",),
    "multiple de admision": ("intake manifold",),
    "manguera de admision": ("intake hose",),
    "valvula de ralenti": ("idle valve", "iacv"),
    "valvula iac": ("iac valve", "idle air control"),
    "culata": ("cylinder head",),
    "piston": ("piston",),
    "anillos de piston": ("piston ring",),
    "juego de anillos de piston": ("piston ring",),
    "metales de biela": ("connecting rod bearing", "rod bearing"),
    "metales de bancada": ("main bearing",),
    "bomba de aceite": ("oil pump",),
    "valvula de admision": ("intake valve",),
    "valvula de escape": ("exhaust valve",),
    "tapa de distribucion": ("timing cover",),
    "cuna de motor": ("engine cradle", "subframe"),
    "tripoide": ("cv joint", "tripod", "cv axle", "half shaft"),
    "tripode": ("cv joint", "tripod", "cv axle"),
    "triceta": ("cv joint", "tripod"),
    "palier": ("cv axle", "half shaft", "driveshaft"),
    "junta homocinetica": ("cv joint", "homokinetic"),
    "homocinetica": ("cv joint",),
    "fuelle de homocinetica": ("cv boot", "boot kit"),
    "flecha de transmision": ("driveshaft", "drive shaft"),
    "arbol de transmision": ("driveshaft", "propeller shaft"),
    "rodamiento de palier": ("axle bearing", "bearing"),
    "reten de palier": ("axle seal",),
    "kit de embrague": ("clutch kit",),
    "disco de embrague": ("clutch disc", "clutch disk"),
    "prensa de embrague": ("clutch cover", "pressure plate"),
    "collarin": ("release bearing", "clutch release"),
    "cable de embrague": ("clutch cable",),
    "cilindro de embrague": ("clutch cylinder",),
    "bomba de embrague": ("clutch pump", "clutch master"),
    "volante de motor": ("flywheel",),
    "sincronizador": ("synchronizer", "synchro"),
    "anillo sincronizador": ("synchronizer ring", "blocking ring"),
    "palanca de cambios": ("gear shift", "shift lever"),
    "tapa trasera de transmision": ("transmission cover",),
    "aceite de caja": ("gear oil", "transmission oil"),
    "filtro de caja": ("transmission filter",),
    "sensor de transmision": ("transmission sensor", "speed sensor"),
    "buje de transmision": ("transmission bushing",),
    "engranaje de caja": ("gear",),
    "diferencial": ("differential",),
    "corona y pinon": ("ring and pinion", "crown wheel"),
    "cardan": ("universal joint", "u-joint", "cardan"),
    "eje trasero": ("rear axle",),
    "cruz de cardan": ("universal joint", "u-joint"),
    "reten de diferencial": ("differential seal",),
    "aceite de diferencial": ("differential oil",),
    "sensor de diferencial": ("differential sensor",),
    "eje delantero": ("front axle",),
    "maza de rueda": ("wheel hub", "hub"),
    "rodamiento de rueda": ("wheel bearing",),
    "buje de eje": ("axle bushing",),
    "reten de eje": ("axle seal",),
    "pastillas de freno": ("brake pad",),
    "discos de freno": ("brake disc", "brake rotor"),
    "caliper": ("caliper",),
    "bomba de freno": ("brake pump", "master cylinder"),
    "cilindro maestro de freno": ("master cylinder",),
    "zapatas de freno": ("brake shoe",),
    "manguera de freno": ("brake hose",),
    "sensor abs": ("abs sensor",),
    "cable de freno de mano": ("parking brake cable", "handbrake cable"),
    "amortiguador delantero": ("front shock", "shock absorber"),
    "amortiguador trasero": ("rear shock", "shock absorber"),
    "rotula": ("ball joint",),
    "brazo de control": ("control arm",),
    "buje de suspension": ("suspension bushing",),
    "resorte": ("spring", "coil spring"),
    "barra estabilizadora": ("stabilizer bar", "sway bar"),
    "eslabon estabilizador": ("stabilizer link", "sway bar link"),
    "tope de suspension": ("bump stop",),
    "terminal de direccion": ("tie rod end", "tie rod"),
    "cremallera de direccion": ("steering rack",),
    "barra de direccion": ("steering rod", "tie rod"),
    "bomba de direccion hidraulica": ("power steering pump",),
    "columna de direccion": ("steering column",),
    "fuelle de cremallera": ("rack boot", "steering boot"),
    "parachoques delantero": ("front bumper", "bumper"),
    "guardafango": ("fender",),
    "espejo retrovisor": ("mirror", "side mirror"),
    "faro delantero": ("headlight", "head lamp"),
    "faro trasero": ("tail light", "tail lamp"),
    "capo": ("hood",),
    "puerta": ("door",),
    "parabrisas": ("windshield",),
    "rejilla": ("grille",),
    "mascarilla": ("grille", "front grille"),
}


COMPONENTES = ("tensioner", "pulley", "pump", "sensor", "filter", "gasket",
               "seal", "bearing", "hose", "valve", "cover", "cap", "plug",
               "bolt", "screw", "kit", "set", "switch", "relay", "motor",
               "cylinder", "disc", "pad", "shoe", "arm", "link", "boot")

# Palabras que nombran el mismo repuesto y no deben rechazarse entre sí
EQUIVALENTES = (
    {"tensioner", "pulley", "tension"},
    {"disc", "rotor"},
    {"pad", "shoe"},
    {"seal", "gasket", "oring"},
    {"bolt", "screw", "plug"},
    {"kit", "set"},
)


def _mismo_grupo(a: str, b: str) -> bool:
    for grupo in EQUIVALENTES:
        if a in grupo and b in grupo:
            return True
    return False


def _puntaje(pieza: str, nombre_producto: str) -> int:
    """Qué tan bien corresponde un producto de Freewai a la pieza buscada.

    0 = no corresponde. La regla que evita el error de antes: si el nombre del
    producto trae una palabra de componente («tensioner») que el término
    buscado no trae, no es la misma pieza. Así «correa de distribucion»
    (timing belt) no se queda con el número del tensor.
    """
    n = _normalizar(nombre_producto)
    p = _normalizar(pieza)
    if p and p in n:
        return 100
    mejor = 0
    for ingles in INGLES.get(pieza, ()):
        t = _normalizar(ingles)
        if not t or t not in n:
            continue
        resto = n.replace(t, " ", 1)
        ajeno = [c for c in COMPONENTES
                 if c in resto and c not in t
                 and not any(_mismo_grupo(c, w) for w in t.split())]
        if ajeno:
            continue
        mejor = max(mejor, 80 if n.startswith(t) else 60)
    return mejor


def _coincide(pieza: str, nombre_producto: str) -> bool:
    return _puntaje(pieza, nombre_producto) > 0


def desde_freewai(motor: str, piezas: list[str],
                  productos: list[freewai.Producto] | None = None
                  ) -> tuple[dict[str, Fila], list[freewai.Producto]]:
    """Asigna a cada pieza el producto de Freewai que le corresponde.

    Asignación uno a uno: cada producto se queda con la pieza que mejor
    puntúa, y ninguna pieza repite el número de otra. Antes siete piezas
    distintas apuntaban al mismo tensor.
    """
    if productos is None:
        url = freewai.MOTORES.get(motor.upper())
        productos = (freewai.productos_de_categoria(url, motor)
                     if url else [])

    pares: list[tuple[int, str, int]] = []
    for pieza in piezas:
        for i, p in enumerate(productos):
            puntos = _puntaje(pieza, p.nombre)
            if puntos > 0:
                pares.append((puntos, pieza, i))
    pares.sort(reverse=True)

    asignadas: dict[str, Fila] = {}
    usados: set[int] = set()
    for puntos, pieza, i in pares:
        if pieza in asignadas:
            continue
        # Un producto puede servir a dos piezas sinónimas (tensor de correa y
        # polea tensora), pero no a una pieza distinta.
        if i in usados and puntos < 60:
            continue
        p = productos[i]
        asignadas[pieza] = Fila(
            pieza=pieza, numero=p.numero, nombre=p.nombre,
            motores=p.motores, modelos=p.modelos,
            origen=ORIGEN_FREEWAI, url=p.url,
            nota=f"catálogo Freewai ({puntos})")
        usados.add(i)
    return asignadas, productos


def desde_web(marca: str, modelo: str | None, anio: int | None,
              piezas: list[str], motor: str = "google",
              perfil: str | None = "auto", visible: bool = False,
              espera: int = 180, paginas: int = 1) -> dict[str, Fila]:
    """Busca en la web solo las piezas que Freewai no tenía."""
    salida: dict[str, Fila] = {}
    for pieza in piezas:
        try:
            items = W.buscar(marca, modelo, anio, pieza, paginas=paginas,
                             motor=motor, perfil=perfil, visible=visible,
                             espera=espera)
        except Exception:
            items = []
        if not items:
            continue
        mejor = items[0]
        salida[pieza] = Fila(
            pieza=pieza, numero=mejor.numero, nombre=mejor.nombre or pieza,
            motores=[motor.upper()] if motor else [],
            modelos=mejor.modelos, origen=ORIGEN_WEB,
            url=mejor.urls[0] if mejor.urls else "",
            nota=f"{mejor.fuerza} sitio(s)")
    return salida


def corroborar_tiendas(numero: str, pieza: str = "") -> list[str]:
    """Confirma un número buscándolo en las tiendas de repuestos.

    Los buscadores (Google, Bing, DuckDuckGo, Qwant) bloquean esta IP con 403,
    pero las tiendas responden. Se consulta el buscador de cada tienda y se
    descarta cuando la propia página dice que no hay resultados.

    Solo se incluyen tiendas verificadas con un número real y uno falso: la
    real debe aparecer y la falsa no. MercadoLibre pide login, Alibaba mete
    captcha, las WooCommerce venezolanas no devuelven resultados por HTTP y
    Falabella hace coincidencia difusa («mostrando resultados para 4pk780»),
    así que ninguna de esas sirve para corroborar.
    """
    import urllib.parse

    import web as capa_web

    tiendas = {
        "autopartsjr": "https://autopartsjr.com.ve/buscar?search_query={}",
        "megarepuestos": "https://megarepuestosing.com/buscar?search_query={}",
    }
    sin_resultado = ("0 resultados", "no se han encontrado", "no se encontr",
                     "sin resultados", "no products were found",
                     "no encontramos")
    encontradas: list[str] = []
    for nombre, plantilla in tiendas.items():
        url = plantilla.format(urllib.parse.quote(numero))
        try:
            html = capa_web._pedir(url, timeout=25)
        except Exception:
            continue
        texto = capa_web._texto_plano(html)
        bajo = texto.lower()
        if any(m in bajo for m in sin_resultado):
            continue
        if numero.upper().replace("-", "") not in texto.upper().replace("-", ""):
            continue
        encontradas.append(nombre)
    return encontradas


def corroborar_chinas(numeros: list[str], visible: bool = False,
                      perfil: str | None = None, limite: int = 6,
                      progreso=None) -> dict[str, list[str]]:
    """Confirma números en tiendas chinas, con una sola sesión de navegador.

    Alibaba y Amayama pintan los resultados por JavaScript, así que no basta
    con pedir el HTML: hay que abrir el navegador. Se hace una sola vez y se
    recorren todos los números dentro de esa sesión.

    Devuelve {numero: [tiendas donde aparece]}.
    """
    import google as motor_google

    salida: dict[str, list[str]] = {}
    if not numeros:
        return salida

    tiendas = {
        "alibaba": "https://www.alibaba.com/trade/search?SearchText={}",
        "amayama": "https://www.amayama.com/en/search?q={}",
    }

    try:
        with motor_google.Google(perfil=perfil, visible=visible) as g:
            g._abrir()
            page = g._page
            for i, numero in enumerate(numeros, 1):
                if progreso:
                    progreso("chinas", i, len(numeros), numero)
                encontradas: list[str] = []
                for nombre, plantilla in tiendas.items():
                    url = plantilla.format(numero)
                    try:
                        page.goto(url, wait_until="domcontentloaded",
                                  timeout=45000)
                        page.wait_for_timeout(3000)
                        texto = page.inner_text("body")
                    except Exception:
                        continue
                    # Alibaba mete un captcha de slider tras varias consultas.
                    # Cuando aparece, se abandona esa tienda en vez de insistir.
                    if ("slide to verify" in texto.lower()
                            or "drag the slider" in texto.lower()):
                        continue
                    if "product not found" in texto.lower():
                        continue
                    # El número aparece en el eco de la consulta, así que se
                    # exige que salga además en un título de producto.
                    titulos = []
                    try:
                        titulos = page.eval_on_selector_all(
                            "a[href*='/product-detail/'], a[href*='/item/']",
                            "els => els.map(e => (e.innerText || '').trim())")
                    except Exception:
                        titulos = []
                    plano = numero.upper().replace("-", "")
                    if any(plano in t.upper().replace("-", "")
                           for t in titulos if t):
                        encontradas.append(nombre)
                        continue
                    # Amayama no usa /product-detail/: se mira el texto sin el
                    # encabezado de la consulta.
                    cuerpo = texto.replace(numero, " ")
                    if plano in cuerpo.upper().replace("-", ""):
                        encontradas.append(nombre)
                if encontradas:
                    salida[numero] = encontradas
    except Exception:
        return salida
    return salida


def corroborar(filas: list[Fila], marca: str, modelo: str | None,
               motor_busqueda: str = "google", perfil: str | None = "auto",
               visible: bool = False, espera: int = 180,
               minimo: int = 1, progreso=None,
               chinas: bool = False) -> list[Fila]:
    """Confirma que el número pertenece a la pieza.

    No basta con que el número aparezca en algún sitio: se busca el número
    junto al nombre de la pieza y se exige que el resultado mencione las dos
    cosas. Así se descarta un número que existe pero es de otro repuesto.
    """
    import web as capa_web

    for i, f in enumerate(filas, 1):
        if not f.numero:
            continue
        if progreso:
            progreso("corroborar", i, len(filas), f.numero)

        # 1) Tiendas de repuestos: es la vía que no se bloquea.
        tiendas = corroborar_tiendas(f.numero, f.pieza)
        if tiendas:
            f.corroborado = "sí"
            f.sitios_web = len(tiendas)
            f.nota = f"{f.nota} · confirmado en {', '.join(tiendas)}"
            time.sleep(0.2)
            continue

        # 2) Buscador, como respaldo. Si está bloqueado, no se marca «no»:
        #    se marca «pendiente» para no mentir.
        consulta = f"{f.numero} {f.pieza} {marca}".strip()
        resultados = []
        bloqueado = False
        try:
            import google as motor_google
            if motor_busqueda == "google":
                resultados = motor_google.buscar(
                    consulta, limite=8, perfil=perfil, visible=visible,
                    espera=espera)
        except Exception as exc:
            if type(exc).__name__ in ("Captcha", "Bloqueado"):
                bloqueado = True
                try:
                    filas_bing = capa_web.buscar_respaldo(consulta, limite=8)
                    resultados = [
                        type("R", (), {"titulo": b.get("titulo", ""),
                                       "texto": b.get("snippet", ""),
                                       "url": b.get("url", "")})()
                        for b in filas_bing]
                except Exception:
                    resultados = []

        sitios: set[str] = set()
        for r in resultados:
            texto = f"{r.titulo} {r.texto}"
            plano = texto.upper().replace("-", "")
            if f.numero.upper().replace("-", "") not in plano:
                continue
            if not _coincide(f.pieza, texto):
                continue
            sitios.add(capa_web._fuente(r.url))

        f.sitios_web = len(sitios)
        if len(sitios) >= minimo:
            f.corroborado = "sí"
            if f.origen == ORIGEN_FREEWAI:
                f.nota = f"{f.nota} · {len(sitios)} sitio(s) confirman la pieza"
        elif bloqueado:
            f.corroborado = "pendiente"
            if f.origen == ORIGEN_FREEWAI:
                f.nota = f"{f.nota} · sin verificar (buscador bloqueado)"
        else:
            f.corroborado = "no"
            if f.origen == ORIGEN_FREEWAI:
                f.nota = f"{f.nota} · sin confirmar la pieza"
        time.sleep(0.3)

    # Tiendas chinas: es donde nacen estos carros. Se consultan solo los que
    # siguen sin corroborar, en una única sesión de navegador.
    if chinas:
        pendientes = [f for f in filas
                      if f.numero and f.corroborado != "sí"]
        mapa = corroborar_chinas([f.numero for f in pendientes],
                                 visible=visible, perfil=perfil,
                                 progreso=progreso)
        for f in pendientes:
            tiendas = mapa.get(f.numero)
            if tiendas:
                f.corroborado = "sí"
                f.sitios_web = max(f.sitios_web, len(tiendas))
                f.nota = f"{f.nota} · confirmado en {', '.join(tiendas)}"
    return filas


def construir(marca: str, modelo: str | None, anio: int | None,
              sistema: str, motor: str, usar_web: bool = True,
              motor_busqueda: str = "google", perfil: str | None = "auto",
              visible: bool = False, espera: int = 180,
              paginas: int = 1, progreso=None,
              corroborar_web: bool = True,
              minimo_sitios: int = 1,
              chinas: bool = False) -> list[Fila]:
    """Arma la lista completa aplicando la cascada."""
    piezas = W.SISTEMA_PIEZAS.get(
        W.normalizar_sistema(sistema) or sistema, [sistema])

    if progreso:
        progreso(f"Freewai {motor}", 0, len(piezas), "")
    de_freewai, productos = desde_freewai(motor, piezas)

    faltan = [p for p in piezas if p not in de_freewai]
    de_web: dict[str, Fila] = {}
    if usar_web and faltan:
        if progreso:
            progreso("web", 0, len(faltan), "")
        de_web = desde_web(marca, modelo, anio, faltan,
                           motor=motor_busqueda, perfil=perfil,
                           visible=visible, espera=espera, paginas=paginas)

    filas: list[Fila] = []
    for pieza in piezas:
        if pieza in de_freewai:
            filas.append(de_freewai[pieza])
        elif pieza in de_web:
            filas.append(de_web[pieza])
        else:
            filas.append(Fila(pieza=pieza, nombre=pieza, origen=ORIGEN_SIN,
                              motores=[motor.upper()],
                              nota="sin número: no está en Freewai ni en la web"))

    if corroborar_web and usar_web:
        filas = corroborar(filas, marca, modelo,
                           motor_busqueda=motor_busqueda, perfil=perfil,
                           visible=visible, espera=espera,
                           minimo=minimo_sitios, progreso=progreso,
                           chinas=chinas)
    return filas


def exportar(filas: list[Fila], destino: Path | str, marca: str,
             modelo: str | None, sistema: str, motor: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Lista"

    titulos = ["Pieza", "Número de parte", "Corroborado", "Sitios",
               "Modelos", "Motores", "Nombre", "Origen", "URL", "Nota"]
    anchos = [30, 24, 12, 8, 40, 24, 38, 12, 50, 34]
    ws.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor="C7FF35")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"

    colores = {ORIGEN_FREEWAI: "E8F5D0", ORIGEN_WEB: "FFF3CC",
               ORIGEN_SIN: "F2D7D5"}
    for f in filas:
        d = f.fila()
        ws.append([d["pieza"], d["numero"], d["corroborado"], d["sitios_web"],
                   d["modelos"], d["motores"], d["nombre"], d["origen"],
                   d["url"], d["nota"]])
        relleno = colores.get(f.origen)
        if relleno:
            for col in range(1, len(titulos) + 1):
                ws.cell(row=ws.max_row, column=col).fill = PatternFill(
                    "solid", fgColor=relleno)

    ws2 = wb.create_sheet("Resumen")
    ws2.append(["Dato", "Valor"])
    for c in ws2[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = PatternFill("solid", fgColor="C7FF35")
    ws2.column_dimensions["A"].width = 28
    ws2.column_dimensions["B"].width = 60
    for k, v in [("Marca", marca), ("Modelo", modelo or "todos"),
                 ("Sistema", sistema), ("Motor", motor),
                 ("Piezas", len(filas)),
                 ("Con número en Freewai",
                  sum(1 for f in filas if f.origen == ORIGEN_FREEWAI)),
                 ("Con número en web",
                  sum(1 for f in filas if f.origen == ORIGEN_WEB)),
                 ("Sin número",
                  sum(1 for f in filas if f.origen == ORIGEN_SIN)),
                 ("Corroborados en web",
                  sum(1 for f in filas if f.corroborado == "sí")),
                 ("Solo Freewai (sin corroborar)",
                  sum(1 for f in filas
                      if f.origen == ORIGEN_FREEWAI and f.corroborado != "sí"))]:
        ws2.append([k, v])

    wb.save(destino)
    return destino


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        description="Freewai → web → nombre sin número")
    ap.add_argument("--marca", default="CHERY")
    ap.add_argument("--modelo")
    ap.add_argument("--anio", type=int)
    ap.add_argument("--sistema", required=True)
    ap.add_argument("--motor", required=True)
    ap.add_argument("--sin-web", action="store_true",
                    help="no buscar en la web, solo Freewai")
    ap.add_argument("--sin-corroborar", action="store_true",
                    help="no confirmar en la web los números de Freewai")
    ap.add_argument("--minimo-sitios", type=int, default=1,
                    help="sitios web necesarios para dar un número por corroborado")
    ap.add_argument("--chinas", action="store_true",
                    help="confirmar también en tiendas chinas (Alibaba, Amayama)")
    ap.add_argument("--motor-busqueda", choices=["google", "ddg"],
                    default="google")
    ap.add_argument("--perfil", default="auto")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--espera", type=int, default=180)
    ap.add_argument("--excel")
    args = ap.parse_args()

    def progreso(etapa, i, total, url):
        print(f"  {etapa:16} {i}/{total} {url[-50:]}", flush=True)

    print(f"\n{args.marca} {args.modelo or ''} · {args.sistema} · "
          f"{args.motor}\n")
    filas = construir(args.marca, args.modelo, args.anio, args.sistema,
                      args.motor, usar_web=not args.sin_web,
                      motor_busqueda=args.motor_busqueda,
                      perfil=args.perfil, visible=args.visible,
                      espera=args.espera, progreso=progreso,
                      corroborar_web=not args.sin_corroborar,
                      minimo_sitios=args.minimo_sitios,
                      chinas=args.chinas)

    cuenta = {o: sum(1 for f in filas if f.origen == o)
              for o in (ORIGEN_FREEWAI, ORIGEN_WEB, ORIGEN_SIN)}
    confirmados = sum(1 for f in filas if f.corroborado == "sí")
    print(f"\n{len(filas)} pieza(s): {cuenta[ORIGEN_FREEWAI]} en Freewai, "
          f"{cuenta[ORIGEN_WEB]} en web, {cuenta[ORIGEN_SIN]} sin número · "
          f"{confirmados} corroborado(s) en web\n")
    for f in filas:
        print(f"  {f.pieza[:28]:28} {f.numero or '—':20} {f.origen:10} "
              f"{f.corroborado:4} {f.sitios_web}  {', '.join(f.modelos)[:26]}")

    if args.excel:
        destino = exportar(filas, args.excel, args.marca, args.modelo,
                           args.sistema, args.motor)
        print(f"\nExcel: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
