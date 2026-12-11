"""Consultas de solo lectura sobre partsbot.db (catálogo y compatibilidades)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_POR_DEFECTO = Path(__file__).resolve().parent.parent / "partsbot" / "partsbot.db"


class Catalogo:
    def __init__(self, ruta: Path | str | None = None):
        self.ruta = Path(ruta) if ruta else DB_POR_DEFECTO
        if not self.ruta.exists():
            raise FileNotFoundError(f"No se encontró la base: {self.ruta}")
        self.con = sqlite3.connect(f"file:{self.ruta}?mode=ro", uri=True, check_same_thread=False)
        self.con.row_factory = sqlite3.Row

    def cerrar(self) -> None:
        self.con.close()

    # ------------------------------------------------------------------ marcas
    def marcas(self) -> list[dict]:
        filas = self.con.execute(
            """
            SELECT marca_vehiculo AS marca, COUNT(DISTINCT modelo_vehiculo) AS modelos,
                   COUNT(*) AS piezas
            FROM compatibilidades
            WHERE marca_vehiculo IS NOT NULL AND TRIM(marca_vehiculo) <> ''
            GROUP BY marca_vehiculo
            ORDER BY piezas DESC
            """
        ).fetchall()
        return [dict(f) for f in filas]

    def modelos(self, marca: str) -> list[dict]:
        filas = self.con.execute(
            """
            SELECT modelo_vehiculo AS modelo, MIN(anio_inicio) AS desde,
                   MAX(anio_fin) AS hasta, COUNT(*) AS piezas
            FROM compatibilidades
            WHERE UPPER(marca_vehiculo) = UPPER(?)
              AND modelo_vehiculo IS NOT NULL AND TRIM(modelo_vehiculo) <> ''
            GROUP BY modelo_vehiculo
            ORDER BY piezas DESC
            """,
            (marca,),
        ).fetchall()
        return [dict(f) for f in filas]

    # ------------------------------------------------------------------ piezas
    def piezas(self, marca: str, modelo: str | None = None, anio: int | None = None) -> list[dict]:
        sql = """
            SELECT a.id, a.numero_oem, a.codigo_oe, a.codigo_oem, a.codigo_aftermarket,
                   a.marca, a.descripcion, a.categoria, a.calidad, a.precio_fob,
                   a.precio_venta_calculado, a.imagen_url,
                   cp.modelo_vehiculo, cp.anio_inicio, cp.anio_fin, cp.origen
            FROM compatibilidades cp
            JOIN autopartes a ON a.id = cp.autoparte_id
            WHERE UPPER(cp.marca_vehiculo) = UPPER(?)
        """
        params: list = [marca]
        if modelo:
            sql += " AND UPPER(cp.modelo_vehiculo) LIKE UPPER(?)"
            params.append(f"%{modelo}%")
        if anio:
            sql += " AND (cp.anio_inicio IS NULL OR cp.anio_inicio <= ?) AND (cp.anio_fin IS NULL OR cp.anio_fin >= ?)"
            params.extend([anio, anio])
        sql += " ORDER BY a.descripcion, a.numero_oem"
        filas = self.con.execute(sql, params).fetchall()
        return [dict(f) for f in filas]

    def compatibilidad(self, numero: str) -> list[dict]:
        filas = self.con.execute(
            """
            SELECT DISTINCT cp.marca_vehiculo AS marca, cp.modelo_vehiculo AS modelo,
                   cp.anio_inicio AS desde, cp.anio_fin AS hasta
            FROM compatibilidades cp
            JOIN autopartes a ON a.id = cp.autoparte_id
            WHERE UPPER(a.numero_oem) = UPPER(?)
               OR UPPER(a.codigo_oe) = UPPER(?)
               OR UPPER(a.codigo_oem) = UPPER(?)
               OR UPPER(a.codigo_aftermarket) = UPPER(?)
            ORDER BY cp.marca_vehiculo, cp.modelo_vehiculo, cp.anio_inicio
            """,
            (numero, numero, numero, numero),
        ).fetchall()
        return [dict(f) for f in filas]

    def compatibilidad_lote(self, numeros: list[str]) -> dict[str, list[dict]]:
        """Compatibilidades de varios números en una sola pasada (cotejo cruzado)."""
        salida: dict[str, list[dict]] = {}
        limpios = [n for n in numeros if n]
        for i in range(0, len(limpios), 400):
            lote = [n.upper() for n in limpios[i:i + 400]]
            marcas = ",".join("?" * len(lote))
            filas = self.con.execute(
                f"""
                SELECT UPPER(a.numero_oem) AS numero, cp.marca_vehiculo AS marca,
                       cp.modelo_vehiculo AS modelo, cp.anio_inicio AS desde,
                       cp.anio_fin AS hasta
                FROM compatibilidades cp
                JOIN autopartes a ON a.id = cp.autoparte_id
                WHERE UPPER(a.numero_oem) IN ({marcas})
                """,
                lote,
            ).fetchall()
            for f in filas:
                salida.setdefault(f["numero"], []).append(dict(f))
        return salida

    def buscar_numero(self, texto: str, limite: int = 50) -> list[dict]:
        patron = f"%{texto}%"
        filas = self.con.execute(
            """
            SELECT DISTINCT a.numero_oem, a.descripcion, a.marca, a.precio_fob
            FROM autopartes a
            WHERE a.numero_oem LIKE ? OR a.codigo_oe LIKE ?
               OR a.codigo_oem LIKE ? OR a.codigo_aftermarket LIKE ?
            LIMIT ?
            """,
            (patron, patron, patron, patron, limite),
        ).fetchall()
        return [dict(f) for f in filas]

    def stats(self) -> dict:
        return {
            "autopartes": self.con.execute("SELECT COUNT(*) FROM autopartes").fetchone()[0],
            "compatibilidades": self.con.execute("SELECT COUNT(*) FROM compatibilidades").fetchone()[0],
            "vehiculos": self.con.execute("SELECT COUNT(*) FROM catalogo_vehiculos").fetchone()[0],
            "modelos": self.con.execute(
                "SELECT COUNT(DISTINCT marca_vehiculo || '|' || modelo_vehiculo) FROM compatibilidades"
            ).fetchone()[0],
        }
