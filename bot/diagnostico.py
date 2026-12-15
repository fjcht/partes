"""Diagnóstico de red desde donde corre el bot.

Sirve para saber qué fuentes responden desde la nube (GitHub Actions) y cuáles
bloquean por IP. Se corre con `python diagnostico.py` y no toca nada.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request

OBJETIVOS = {
    "freewai-buscar": "https://www.freewai.com/search?keyword={}",
    "freewai-home": "https://www.freewai.com/",
    "google": "https://www.google.com/search?q={}",
    "bing": "https://www.bing.com/search?q={}",
    "autopartsjr": "https://autopartsjr.com.ve/buscar?search_query={}",
    "megarepuestos": "https://megarepuestosing.com/buscar?search_query={}",
    "alibaba": "https://www.alibaba.com/trade/search?SearchText={}",
}

CABECERAS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/120.0 Safari/537.36"),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}


def probar(nombre: str, plantilla: str, consulta: str) -> None:
    url = plantilla.format(urllib.parse.quote(consulta))
    peticion = urllib.request.Request(url, headers=CABECERAS)
    try:
        with urllib.request.urlopen(peticion, timeout=25) as r:
            cuerpo = r.read()
            texto = cuerpo.decode("utf-8", "ignore")
            tiene = consulta.upper().replace("-", "") in texto.upper().replace("-", "")
            print(f"  {nombre:18} HTTP {r.status} len={len(cuerpo):8} "
                  f"numero_presente={tiene}", flush=True)
    except urllib.error.HTTPError as exc:
        print(f"  {nombre:18} HTTP {exc.code} (bloqueado)", flush=True)
    except Exception as exc:
        print(f"  {nombre:18} ERR {type(exc).__name__}: {str(exc)[:40]}", flush=True)


def main() -> int:
    consulta = "4PK684"
    print(f"Consulta de prueba: {consulta}\n", flush=True)
    for nombre, plantilla in OBJETIVOS.items():
        probar(nombre, plantilla, consulta)

    # Lo que de verdad usa el bot: Playwright contra Google.
    print("\n== google.buscar (Playwright) ==", flush=True)
    try:
        import google as motor_google
        res = motor_google.buscar(consulta, limite=5, perfil=None)
        print(f"  resultados: {len(res)}", flush=True)
        for r in res[:3]:
            print(f"    - {r.titulo[:50]} | {r.url[:45]}", flush=True)
    except Exception as exc:
        print(f"  {type(exc).__name__}: {str(exc)[:90]}", flush=True)

    print("\n== webpartes.buscar ==", flush=True)
    try:
        import webpartes as W
        items = W.buscar("CHERY", "X1", 2016, "correa de motor",
                         paginas=1, motor="google", perfil=None)
        print(f"  numeros: {len(items)}", flush=True)
        for it in items[:3]:
            print(f"    - {it.numero} | {it.nombre[:40]}", flush=True)
    except Exception as exc:
        print(f"  {type(exc).__name__}: {str(exc)[:90]}", flush=True)

    # Igual que auto.py: sin modelo y con el sistema completo.
    print("\n== webpartes.buscar (sin modelo, sistema) ==", flush=True)
    try:
        import webpartes as W
        items = W.buscar("CHERY", None, 2016, "distribucion",
                         paginas=1, motor="google", perfil=None)
        print(f"  numeros: {len(items)}", flush=True)
        for it in items[:3]:
            print(f"    - {it.numero} | {it.nombre[:40]}", flush=True)
    except Exception as exc:
        print(f"  {type(exc).__name__}: {str(exc)[:90]}", flush=True)

    print("\n== freewai.productos_de_categoria (ruta real) ==", flush=True)
    try:
        import freewai
        for motor in ("SQR477", "SQR473", "F4J15"):
            url = freewai.MOTORES.get(motor)
            try:
                prods = freewai.productos_de_categoria(url, motor)
                print(f"  {motor}: {len(prods)} productos", flush=True)
                for p in prods[:2]:
                    print(f"    - {p.numero} | {p.nombre[:40]}", flush=True)
            except Exception as exc:
                print(f"  {motor}: {type(exc).__name__}: {str(exc)[:70]}",
                      flush=True)
    except Exception as exc:
        print(f"  {type(exc).__name__}: {str(exc)[:90]}", flush=True)

    # ¿Por qué 0 productos? Se mira la respuesta cruda de Freewai.
    print("\n== freewai respuesta cruda ==", flush=True)
    try:
        import web as capa_web
        import freewai
        url = freewai.MOTORES["SQR473"]
        html = capa_web._pedir(url, timeout=30)
        print(f"  url: {url}", flush=True)
        print(f"  bytes: {len(html)}", flush=True)
        print(f"  enlaces producto: {len(freewai.PATRON_PRODUCTO.findall(html))}",
              flush=True)
        texto = capa_web._texto_plano(html)
        print(f"  texto: {texto[:220]}", flush=True)
    except Exception as exc:
        print(f"  {type(exc).__name__}: {str(exc)[:90]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
