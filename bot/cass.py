"""Cliente mínimo de CassChoice (merchant.casschoice.com).

Solo usa la librería estándar: login por usuario/contraseña, sesión con cookie
y las dos llamadas que sirven para el bot:

  * query_commodity(partsNumbers)  -> detalle, precios, marcas y reemplazos
  * query_commodity_by_category()  -> catálogo paginado filtrado por marca

Las credenciales se leen del .env de partsbot; nunca se escriben aquí.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE_POR_DEFECTO = "https://merchant.casschoice.com"
ENV_POR_DEFECTO = Path(__file__).resolve().parent.parent / "partsbot" / ".env"

QUERY_COMMODITY = "/api/method/merchant_app.api.product.ProductController.query_commodity"
BY_CATEGORY = "/api/method/merchant_app.api.product.ProductController.query_commodity_by_category"


def leer_env(ruta: Path | str | None = None) -> dict:
    ruta = Path(ruta) if ruta else ENV_POR_DEFECTO
    datos: dict[str, str] = {}
    if not ruta.exists():
        return datos
    for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        datos[clave.strip()] = valor.strip().strip('"').strip("'")
    return datos


class CassError(RuntimeError):
    pass


class CassClient:
    def __init__(self, env: dict | None = None, base_url: str | None = None, timeout: int = 90):
        self.env = env if env is not None else leer_env()
        self.base = (base_url or self.env.get("CASS_BASE_URL") or BASE_POR_DEFECTO).rstrip("/")
        self.timeout = timeout
        self._sid: str | None = None
        self._opener: urllib.request.OpenerDirector | None = None

    # ------------------------------------------------------------------ sesión
    def login(self) -> str:
        usuario = self.env.get("CASS_USUARIO", "")
        password = self.env.get("CASS_PASSWORD", "")
        if not usuario or not password:
            raise CassError("Faltan CASS_USUARIO / CASS_PASSWORD en el .env de partsbot")

        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        cuerpo = urllib.parse.urlencode({"usr": usuario, "pwd": password}).encode()
        req = urllib.request.Request(
            self.base + "/api/method/login",
            data=cuerpo,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0",
            },
            method="POST",
        )
        with opener.open(req, timeout=self.timeout) as r:
            respuesta = json.loads(r.read().decode("utf-8", "replace"))
        if respuesta.get("message") != "Logged In":
            raise CassError(f"Login rechazado: {respuesta}")

        sid = next((c.value for c in cj if c.name == "sid"), None)
        if not sid:
            raise CassError("El login no devolvió cookie de sesión")
        self._sid = sid
        self._opener = opener
        return sid

    def _post(self, ruta: str, cuerpo: dict, reintentos: int = 3) -> dict:
        if self._opener is None or self._sid is None:
            self.login()
        assert self._opener is not None
        headers = {
            "Cookie": f"sid={self._sid}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        }
        ultimo: Exception | None = None
        for intento in range(reintentos):
            req = urllib.request.Request(
                self.base + ruta,
                data=json.dumps(cuerpo).encode(),
                headers=headers,
                method="POST",
            )
            try:
                with self._opener.open(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:
                detalle = e.read().decode("utf-8", "replace")[:300]
                if "session_expired" in detalle and intento == 0:
                    self.login()
                    headers["Cookie"] = f"sid={self._sid}"
                    continue
                ultimo = CassError(f"HTTP {e.code}: {detalle}")
            except Exception as e:  # red, timeout, JSON
                ultimo = e
            time.sleep(1.5 * (intento + 1))
        raise CassError(f"Fallo al llamar {ruta}: {ultimo}")

    # ------------------------------------------------------------------ datos
    def query_commodity(self, numeros: list[str]) -> dict[str, dict]:
        """Devuelve {numero: {total, productos:[...]}} para una lista de números."""
        numeros = [n.strip() for n in numeros if n and n.strip()]
        if not numeros:
            return {}
        salida: dict[str, dict] = {}
        for i in range(0, len(numeros), 50):
            lote = numeros[i:i + 50]
            payload = self._post(QUERY_COMMODITY, {"partsNumbers": lote})
            data = (payload.get("message") or {}).get("data") or {}
            for fila in data.get("results", []):
                salida[fila.get("parts_number", "")] = fila
        return salida

    def by_category(self, marca: str, pagina: int = 1, tamano: int = 50) -> dict:
        payload = self._post(
            BY_CATEGORY,
            {"page": pagina, "pageSize": tamano, "brand": [marca]},
        )
        data = (payload.get("message") or {}).get("data") or {}
        return {
            "results": data.get("results", []),
            "total": data.get("total", 0),
            "pagina": pagina,
        }

    def marcas(self, tamano: int = 200) -> list[str]:
        """Marcas presentes en el catálogo en vivo (muestreo del listado)."""
        vistos: set[str] = set()
        pagina = 1
        while pagina <= 10:
            data = self.by_category("", pagina=pagina, tamano=tamano)
            filas = data["results"]
            if not filas:
                break
            for fila in filas:
                for p in fila.get("products", []):
                    if p.get("brand_name"):
                        vistos.add(p["brand_name"])
            pagina += 1
        return sorted(vistos)


def precio_usd(producto: dict) -> float | None:
    precios = ((producto.get("price") or {}).get("prices")) or []
    for p in precios:
        if p.get("currency") == "USD":
            return p.get("default_price")
    return None


def precio_cny(producto: dict) -> float | None:
    precios = ((producto.get("price") or {}).get("prices")) or []
    for p in precios:
        if p.get("currency") == "CNY":
            return p.get("default_price")
    return None


def stock(producto: dict) -> int | None:
    precios = ((producto.get("price") or {}).get("prices")) or []
    for p in precios:
        if p.get("stock_quantity") is not None:
            return p.get("stock_quantity")
    return producto.get("quantity")
