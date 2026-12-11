"""Núcleo del bot: marca + modelo + sistema -> números de parte con precio y compatibilidad."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from cass import CassClient, precio_cny, precio_usd, stock
from db import Catalogo
from sistemas import clasificar, claves, normalizar_sistema


@dataclass
class Pieza:
    numero: str
    descripcion: str
    sistema: str
    precio_fob_local: float | None = None
    precio_usd: float | None = None
    precio_cny: float | None = None
    stock: int | None = None
    marcas: list[str] = field(default_factory=list)
    reemplazos: list[str] = field(default_factory=list)
    modelos: list[str] = field(default_factory=list)
    anios: str = ""
    versiones: int = 0
    en_vivo: bool = False
    origen: str = "catalogo"
    url: str = ""

    def fila(self, margen: float = 0.06) -> dict:
        base = self.precio_usd if self.precio_usd is not None else self.precio_fob_local
        venta = round(base * (1 + margen), 2) if base is not None else None
        return {
            "numero": self.numero,
            "descripcion": self.descripcion,
            "sistema": self.sistema,
            "fob_usd": round(base, 2) if base is not None else "",
            "venta_usd": venta if venta is not None else "",
            "stock": self.stock if self.stock is not None else "",
            "marcas": ", ".join(self.marcas),
            "reemplazos": ", ".join(self.reemplazos),
            "versiones": self.versiones,
            "modelos": "; ".join(self.modelos),
            "anios": self.anios,
            "en_vivo": "sí" if self.en_vivo else "no",
            "origen": self.origen,
            "url": self.url,
        }


class PartsBot:
    def __init__(self, db: Path | str | None = None, env: Path | str | None = None, margen: float = 0.06):
        self.catalogo = Catalogo(db)
        self.cass = CassClient(env=env)
        self.margen = margen

    # ------------------------------------------------------------------ búsqueda
    def buscar(self, marca: str, modelo: str | None = None, sistema: str | None = None,
               anio: int | None = None, limite_vivo: int = 200,
               incluir_web: bool = False) -> list[Pieza]:
        sistema_norm = normalizar_sistema(sistema)
        filas = self.catalogo.piezas(marca, modelo, anio)

        agrupadas: dict[str, dict] = {}
        for f in filas:
            numero = (f.get("numero_oem") or "").strip()
            if not numero:
                continue
            clave = numero.upper()
            item = agrupadas.setdefault(clave, {
                "numero": numero,
                "descripcion": f.get("descripcion") or numero,
                "precio": f.get("precio_fob"),
                "modelos": set(),
                "desde": None,
                "hasta": None,
            })
            if f.get("modelo_vehiculo"):
                item["modelos"].add(f["modelo_vehiculo"])
            if f.get("anio_inicio") and (item["desde"] is None or f["anio_inicio"] < item["desde"]):
                item["desde"] = f["anio_inicio"]
            if f.get("anio_fin") and (item["hasta"] is None or f["anio_fin"] > item["hasta"]):
                item["hasta"] = f["anio_fin"]

        piezas: list[Pieza] = []
        for item in agrupadas.values():
            sis = clasificar(item["descripcion"], item["numero"])
            if sistema_norm and sis != sistema_norm:
                continue
            piezas.append(Pieza(
                numero=item["numero"],
                descripcion=item["descripcion"],
                sistema=sis,
                precio_fob_local=item["precio"],
                modelos=sorted(item["modelos"]),
                anios=f"{item['desde'] or ''}-{item['hasta'] or ''}".strip("-"),
                versiones=len(item["modelos"]),
            ))

        piezas.sort(key=lambda p: (p.sistema, p.descripcion.lower(), p.numero))
        self._cotejar_marca(piezas, marca)
        self._enriquecer(piezas[:limite_vivo])
        if incluir_web:
            piezas.extend(self.buscar_web(marca, modelo, sistema, anio,
                                          excluir={p.numero.upper() for p in piezas}))
        return piezas

    # ------------------------------------------------------------------ web
    def buscar_web(self, marca: str, modelo: str | None = None, sistema: str | None = None,
                   anio: int | None = None, excluir: set[str] | None = None,
                   max_paginas: int = 5) -> list[Pieza]:
        """Busca números fuera de CassChoice/partsfinds y los verifica en CassChoice."""
        import web as capa_web

        excluir = excluir or set()
        termino = sistema or "repuesto"
        hallazgos = capa_web.buscar(marca, modelo, termino, max_paginas=max_paginas)
        capa_web.verificar_en_casschoice(hallazgos, self.cass)

        salida: list[Pieza] = []
        sistema_buscado = normalizar_sistema(sistema)
        palabras = claves(sistema)
        for h in hallazgos:
            if h.numero.upper() in excluir:
                continue
            if palabras:
                bajo = f"{h.titulo} {h.contexto}".lower()
                if not any(p in bajo for p in palabras):
                    continue
            contexto = h.contexto.strip()
            if len(contexto) > 90:
                corte = contexto[:90].rsplit(" ", 1)[0]
                contexto = corte + "…"
            salida.append(Pieza(
                numero=h.numero,
                descripcion=contexto or h.numero,
                sistema=sistema_buscado or clasificar(h.contexto, h.numero),
                precio_usd=h.precio_usd,
                en_vivo=h.en_casschoice,
                origen=f"web:{h.fuente}",
                url=h.url,
            ))
        return salida

    def _cotejar_marca(self, piezas: list[Pieza], marca: str) -> None:
        """Cuenta en cuántos modelos de la MISMA marca sirve cada número."""
        if not piezas:
            return
        compat = self.catalogo.compatibilidad_lote([p.numero for p in piezas])
        for p in piezas:
            filas = [f for f in compat.get(p.numero.upper(), [])
                     if (f.get("marca") or "").upper() == marca.upper()]
            if not filas:
                continue
            modelos = sorted({f["modelo"] for f in filas if f.get("modelo")})
            p.modelos = modelos
            p.versiones = len(modelos)
            desde = min((f["desde"] for f in filas if f.get("desde")), default=None)
            hasta = max((f["hasta"] for f in filas if f.get("hasta")), default=None)
            p.anios = f"{desde or ''}-{hasta or ''}".strip("-")

    def _enriquecer(self, piezas: list[Pieza]) -> None:
        if not piezas:
            return
        numeros = [p.numero for p in piezas]
        try:
            vivo = self.cass.query_commodity(numeros)
        except Exception as e:  # sin red o sesión: se entrega lo local
            print(f"[aviso] no se pudo consultar CassChoice en vivo: {e}")
            return

        for p in piezas:
            fila = vivo.get(p.numero) or vivo.get(p.numero.upper())
            if not fila:
                continue
            p.en_vivo = True
            productos = fila.get("products") or []
            marcas, reemplazos = set(), set()
            for prod in productos:
                if prod.get("brand_name"):
                    marcas.add(prod["brand_name"])
                for rep in prod.get("replace_parts_numbers") or []:
                    if rep.get("parts_number"):
                        reemplazos.add(rep["parts_number"])
                if p.precio_usd is None:
                    p.precio_usd = precio_usd(prod)
                if p.precio_cny is None:
                    p.precio_cny = precio_cny(prod)
                if p.stock is None:
                    p.stock = stock(prod)
            p.marcas = sorted(marcas)
            p.reemplazos = sorted(reemplazos - {p.numero})

    # ------------------------------------------------------------------ cotejo
    def cotejar(self, numero: str) -> dict:
        compat = self.catalogo.compatibilidad(numero)
        vivo = {}
        try:
            vivo = self.cass.query_commodity([numero]).get(numero, {})
        except Exception as e:
            print(f"[aviso] sin consulta en vivo: {e}")

        reemplazos = set()
        marcas = set()
        precio = None
        for prod in (vivo.get("products") or []):
            if prod.get("brand_name"):
                marcas.add(prod["brand_name"])
            for rep in prod.get("replace_parts_numbers") or []:
                if rep.get("parts_number"):
                    reemplazos.add(rep["parts_number"])
            precio = precio or precio_usd(prod)

        return {
            "numero": numero,
            "compatibilidades": compat,
            "total_versiones": len(compat),
            "reemplazos": sorted(reemplazos - {numero}),
            "marcas": sorted(marcas),
            "precio_usd": precio,
        }

    # ------------------------------------------------------------------ export
    @staticmethod
    def exportar_csv(piezas: list[Pieza], destino: Path | str, margen: float = 0.06) -> Path:
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        campos = ["numero", "descripcion", "sistema", "fob_usd", "venta_usd", "stock",
                  "marcas", "reemplazos", "versiones", "modelos", "anios", "en_vivo",
                  "origen", "url"]
        with destino.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=campos, delimiter=";")
            w.writeheader()
            for p in piezas:
                w.writerow(p.fila(margen))
        return destino
