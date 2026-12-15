"""Capa web: busca números de parte fuera de CassChoice y partsfinds.

Estrategia:
  1. Consulta DuckDuckGo (HTML) con la consulta armada en español e inglés.
  2. Abre las páginas de resultado y extrae candidatos a número de parte.
  3. Devuelve cada candidato con su contexto y la URL de donde salió.

No requiere claves ni navegador: solo HTTP con la librería estándar.
"""

from __future__ import annotations

import html as htmlmod
import os
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass, field

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

DDG = "https://html.duckduckgo.com/html/"

# Número de parte: bloques alfanuméricos con guiones, con al menos un dígito.
PATRON_NUMERO = re.compile(r"\b(?=[A-Z0-9\-]{6,24}\b)(?=[A-Z0-9\-]*\d)[A-Z0-9][A-Z0-9\-]{4,22}[A-Z0-9]\b")

RUIDO = {
    "HTTP", "HTTPS", "HTML", "JAVASCRIPT", "WINDOWS", "ANDROID", "IPHONE",
    "WHATSAPP", "MERCADOLIBRE", "MERCADO", "ENVIO", "GRATIS", "CUOTAS",
    "DESCUENTO", "OFERTA", "ORIGINAL", "GARANTIA", "DELANTERO", "TRASERO",
}

# Rangos de años (2020-2026) y medidas (1.5, 12V) no son números de parte.
ANIO = re.compile(r"^(19|20)\d{2}[-–—](19|20)\d{2}$")


@dataclass
class Hallazgo:
    numero: str
    contexto: str
    url: str
    fuente: str
    consulta: str
    titulo: str = ""
    veces: int = 1
    en_casschoice: bool = False
    precio_usd: float | None = None

    def fila(self) -> dict:
        return {
            "numero": self.numero,
            "contexto": self.contexto,
            "fuente": self.fuente,
            "url": self.url,
            "veces": self.veces,
            "en_casschoice": "sí" if self.en_casschoice else "no",
            "precio_usd": self.precio_usd if self.precio_usd is not None else "",
        }


def _pedir(url: str, datos: bytes | None = None, timeout: int = 25) -> str:
    req = urllib.request.Request(
        url,
        data=datos,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "es-VE,es;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        crudo = r.read()
    for cod in ("utf-8", "latin-1"):
        try:
            return crudo.decode(cod)
        except UnicodeDecodeError:
            continue
    return crudo.decode("utf-8", "replace")


def _pedir_bytes(url: str, timeout: int = 20) -> bytes:
    """Descarga binaria (imágenes)."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "image/avif,image/webp,image/*,*/*;q=0.8",
            "Accept-Language": "es-VE,es;q=0.9,en;q=0.8",
            "Referer": url,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _texto_plano(html: str) -> str:
    html = re.sub(r"<script.*?</script>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<style.*?</style>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<[^>]+>", " ", html)
    html = htmlmod.unescape(html)
    return re.sub(r"\s+", " ", html)


def _url_real(ddg_url: str) -> str:
    """DuckDuckGo envuelve los enlaces en /l/?uddg=<url>."""
    if "uddg=" in ddg_url:
        q = urllib.parse.urlparse(ddg_url).query
        destino = urllib.parse.parse_qs(q).get("uddg", [""])[0]
        if destino:
            return destino
    if ddg_url.startswith("//"):
        return "https:" + ddg_url
    return ddg_url


def buscar_bing(consulta: str, limite: int = 10) -> list[dict]:
    """Respaldo cuando Google pide captcha o DuckDuckGo limita."""
    url = "https://www.bing.com/search?" + urllib.parse.urlencode(
        {"q": consulta, "setlang": "es"})
    try:
        html = _pedir(url)
    except Exception:
        return []
    salida = []
    # Se parte por el marcador en vez de por </li>: los bloques van anidados
    trozos = html.split('<li class="b_algo"')[1:]
    for bloque in trozos:
        m = re.search(r'<h2[^>]*>.*?<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                      bloque, re.S)
        if not m:
            continue
        url_res = htmlmod.unescape(m.group(1))
        if "bing.com/ck/a" in url_res:
            continue
        p = re.search(r"<p[^>]*>(.*?)</p>", bloque, re.S)
        salida.append({
            "titulo": _texto_plano(m.group(2)).strip(),
            "url": url_res,
            "snippet": _texto_plano(p.group(1)).strip() if p else "",
        })
        if len(salida) >= limite:
            break
    return salida


def buscar_ddg_html(consulta: str, limite: int = 10) -> list[dict]:
    """DuckDuckGo por HTML, sin JavaScript."""
    url = ("https://html.duckduckgo.com/html/?"
           + urllib.parse.urlencode({"q": consulta}))
    try:
        html = _pedir(url)
    except Exception:
        return []
    salida = []
    for bloque in html.split('class="result__body"')[1:]:
        m = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                      bloque, re.S)
        if not m:
            continue
        s = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', bloque, re.S)
        salida.append({
            "titulo": _texto_plano(m.group(2)).strip(),
            "url": htmlmod.unescape(m.group(1)),
            "snippet": _texto_plano(s.group(1)).strip() if s else "",
        })
        if len(salida) >= limite:
            break
    return salida


def buscar_respaldo(consulta: str, limite: int = 10) -> list[dict]:
    """Bing y, si falla, DuckDuckGo HTML."""
    return buscar_bing(consulta, limite) or buscar_ddg_html(consulta, limite)


def buscar_bing_navegador(consulta: str, limite: int = 8,
                          perfil: str | None = "auto",
                          visible: bool = False) -> list[dict]:
    """Bing con el navegador real: sus resultados se pintan por JavaScript.

    Es el respaldo cuando Google pide captcha. Bing no bloquea por IP.
    """
    import google as motor_google

    salida: list[dict] = []
    try:
        with motor_google.Google(perfil=perfil, visible=visible) as g:
            g._abrir()
            page = g._page
            url = ("https://www.bing.com/search?"
                   + urllib.parse.urlencode({"q": consulta, "setlang": "es"}))
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(1500)
            datos = page.eval_on_selector_all(
                "li.b_algo",
                """els => els.map(e => {
                    const a = e.querySelector('h2 a');
                    const p = e.querySelector('p, .b_caption p');
                    return {titulo: a ? a.innerText : '',
                            url: a ? a.href : '',
                            snippet: p ? p.innerText : ''};
                })""")
            for d in datos:
                if d.get("titulo"):
                    salida.append(d)
                if len(salida) >= limite:
                    break
    except Exception:
        return salida
    return salida


def buscar_google(consulta: str, limite: int = 10) -> list[dict]:
    """Google por HTTP. Devuelve [] casi siempre: exige JavaScript y cookies.

    Se deja como primer motor porque el día que Google sirva HTML plano esto
    funciona sin tocar nada más. La vía que sí trae resultados es el navegador
    (Google con `hl=es&num=20`), y esos hallazgos entran al bot por
    `POST /api/evidencia` o por `confirmar.registrar()`.
    """
    url = "https://www.google.com/search?" + urllib.parse.urlencode(
        {"q": consulta, "hl": "es", "num": str(max(limite, 10))})
    try:
        html = _pedir(url)
    except Exception:
        return []
    salida = []
    for bloque in re.findall(r'<div class="[^"]*"[^>]*>(?:(?!</div>).)*?<h3[^>]*>(.*?)</h3>', html, re.S):
        titulo = _texto_plano(bloque).strip()
        if titulo:
            salida.append({"titulo": titulo, "url": "", "snippet": ""})
        if len(salida) >= limite:
            break
    return salida


def buscar_motor(consulta: str, limite: int = 10, motor: str | None = None) -> list[dict]:
    """Busca en el motor configurado y cae al siguiente si no hay resultados.

    Orden por defecto: google -> duckduckgo -> bing. Se cambia con la variable
    de entorno FCH_BUSCADOR (por ejemplo FCH_BUSCADOR=ddg,google).
    """
    orden = [m.strip().lower() for m in (motor or os.environ.get("FCH_BUSCADOR", "google,ddg,bing")).split(",") if m.strip()]
    motores = {"google": buscar_google, "ddg": buscar_ddg, "bing": buscar_bing}
    for nombre in orden:
        fn = motores.get(nombre)
        if fn is None:
            continue
        try:
            filas = fn(consulta, limite)
        except Exception:
            filas = []
        if filas:
            return filas
    return []


def buscar_ddg(consulta: str, limite: int = 10) -> list[dict]:
    datos = urllib.parse.urlencode({"q": consulta, "kl": "ve-es"}).encode()
    try:
        html = _pedir(DDG, datos=datos)
    except Exception:
        html = ""
    salida = []
    patron = re.compile(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'class="result__snippet"[^>]*>(.*?)</a>',
        re.S,
    )
    for url, titulo, snippet in patron.findall(html):
        salida.append({
            "titulo": _texto_plano(titulo).strip(),
            "url": _url_real(htmlmod.unescape(url)),
            "snippet": _texto_plano(snippet).strip(),
        })
        if len(salida) >= limite:
            break
    if not salida:
        return buscar_bing(consulta, limite)
    return salida


def extraer_numeros(texto: str, limite: int = 12) -> list[tuple[str, str]]:
    """Devuelve [(numero, contexto)] de un texto.

    El patrón solo reconoce mayúsculas, y los listados venezolanos publican el
    número en minúscula («4pk684»). Por eso se busca sobre el texto en
    mayúsculas y el contexto se recorta del original con los mismos índices.
    """
    salida: list[tuple[str, str]] = []
    vistos: set[str] = set()
    alto = texto.upper()
    for m in PATRON_NUMERO.finditer(alto):
        num = m.group(0).strip("-")
        clave = num.replace("-", "").replace(" ", "")
        if clave in vistos:
            continue
        letras = sum(c.isalpha() for c in num)
        digitos = sum(c.isdigit() for c in num)
        if digitos < 3 or letras == 0 and len(num) < 8:
            continue
        if num.upper() in RUIDO:
            continue
        if ANIO.match(num):
            continue
        vistos.add(clave)
        ini = max(0, m.start() - 70)
        fin = min(len(texto), m.end() + 70)
        salida.append((num, texto[ini:fin].strip()))
        if len(salida) >= limite:
            break
    return salida


def _fuente(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower().replace("www.", "")
    if "freewai" in host:
        return "Freewai"
    if "mercadolibre" in host:
        return "Mercado Libre"
    if "partsfinds" in host:
        return "PartsFinds"
    return host or "web"


def buscar(marca: str, modelo: str | None, termino: str,
           sitios: list[str] | None = None, max_paginas: int = 5,
           pausa: float = 0.4) -> list[Hallazgo]:
    """Busca números de parte en la web para marca/modelo/término."""
    base = " ".join(x for x in [marca, modelo, termino, "número de parte"] if x)
    consultas = [base]
    if sitios:
        consultas += [f"site:{s} {marca} {modelo or ''} {termino}".strip() for s in sitios]
    consultas.append(f"{marca} {modelo or ''} {termino} part number OEM".strip())

    urls: list[dict] = []
    vistos_url: set[str] = set()
    for c in consultas:
        for r in buscar_motor(c, limite=8):
            if r["url"] in vistos_url:
                continue
            vistos_url.add(r["url"])
            r["consulta"] = c
            urls.append(r)
        time.sleep(pausa)

    hallazgos: dict[str, Hallazgo] = {}
    for r in urls[:max_paginas]:
        candidatos = extraer_numeros(r["titulo"] + " " + r["snippet"])
        try:
            cuerpo = _texto_plano(_pedir(r["url"]))
            candidatos += extraer_numeros(cuerpo, limite=10)
        except Exception:
            pass
        for num, ctx in candidatos:
            if num in hallazgos:
                hallazgos[num].veces += 1
                continue
            hallazgos[num] = Hallazgo(
                numero=num, contexto=ctx[:180], url=r["url"],
                fuente=_fuente(r["url"]), consulta=r["consulta"],
                titulo=r.get("titulo", ""),
            )
        time.sleep(pausa)

    return sorted(hallazgos.values(), key=lambda h: (-h.veces, h.numero))


def verificar_en_casschoice(hallazgos: list[Hallazgo], cliente) -> None:
    if not hallazgos:
        return
    numeros = [h.numero for h in hallazgos]
    try:
        vivo = cliente.query_commodity(numeros)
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


def _normalizar(texto: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def verificar_aplicacion(numero: str, marca: str, modelo: str | None,
                         anio: int | None, pausa: float = 0.3) -> tuple[int, str, str]:
    """Busca evidencia de que el número sirve para ese vehículo y año.

    Devuelve (score, evidencia, url):
      2 = menciona modelo y año
      1 = menciona el modelo
      0 = sin evidencia
    """
    consulta = " ".join(x for x in [f'"{numero}"', marca, modelo, str(anio) if anio else ""] if x)
    resultados = buscar_motor(consulta, limite=6)
    if not resultados:
        return 0, "sin resultados", ""

    modelo_n = _normalizar(modelo or "")
    tokens = [t for t in modelo_n.split() if len(t) > 2]
    anio_txt = str(anio) if anio else ""

    for r in resultados:
        blob = _normalizar(f"{r['titulo']} {r['snippet']}")
        if numero.lower().replace("-", "") not in blob.replace("-", ""):
            continue
        coincide_modelo = bool(tokens) and all(t in blob for t in tokens)
        coincide_anio = bool(anio_txt) and anio_txt in blob
        if coincide_modelo and coincide_anio:
            return 2, f"{modelo} {anio}", r["url"]
        if coincide_modelo:
            return 1, f"{modelo}", r["url"]

    for r in resultados:
        blob = _normalizar(f"{r['titulo']} {r['snippet']}")
        if bool(tokens) and all(t in blob for t in tokens):
            return 1, f"{modelo} (sin año)", r["url"]

    return 0, "sin evidencia", resultados[0]["url"] if resultados else ""
