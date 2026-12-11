"""CLI del bot de repuestos.

Ejemplos:
  python bot.py --marca CHERY --modelo "Tiggo 7 Pro" --sistema motor
  python bot.py --marca TOYOTA --modelo Corolla --anio 2015
  python bot.py --numero F4J16-3705110AB
  python bot.py --marcas
  python bot.py --modelos CHERY
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nucleo import PartsBot
from sistemas import sistemas_disponibles

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def tabla(filas: list[dict], columnas: list[str]) -> str:
    if not filas:
        return "(sin resultados)"
    anchos = {c: len(c) for c in columnas}
    for f in filas:
        for c in columnas:
            anchos[c] = max(anchos[c], len(str(f.get(c, ""))))
    linea = "  ".join(c.ljust(anchos[c]) for c in columnas)
    sep = "  ".join("-" * anchos[c] for c in columnas)
    cuerpo = [
        "  ".join(str(f.get(c, "")).ljust(anchos[c]) for c in columnas)
        for f in filas
    ]
    return "\n".join([linea, sep] + cuerpo)


def main() -> int:
    ap = argparse.ArgumentParser(description="Bot de números de parte FCH AutoLab")
    ap.add_argument("--marca")
    ap.add_argument("--modelo")
    ap.add_argument("--anio", type=int)
    ap.add_argument("--sistema", help=f"uno de: {', '.join(sistemas_disponibles())}")
    ap.add_argument("--numero", help="cotejar un número de parte puntual")
    ap.add_argument("--marcas", action="store_true", help="listar marcas del catálogo")
    ap.add_argument("--modelos", metavar="MARCA", help="listar modelos de una marca")
    ap.add_argument("--limite", type=int, default=200, help="máximo de piezas a consultar en vivo")
    ap.add_argument("--web", action="store_true",
                    help="buscar también en la web los que no están en CassChoice (bajo pedido)")
    ap.add_argument("--csv", help="guardar resultados en CSV")
    ap.add_argument("--excel", help="guardar libro Excel (Lista, Cruce, Cotización, Resumen)")
    ap.add_argument("--ficha", metavar="SISTEMA",
                    help="ficha verificada de un sistema (ej. distribucion) para marca/año/modelo")
    ap.add_argument("--confirmados", action="store_true",
                    help="listar números confirmados por 3+ plataformas")
    ap.add_argument("--bulk", help="generar xlsx de importación masiva (Part Number, Parts Brand, Quantity)")
    ap.add_argument("--margen", type=float, default=0.06)
    args = ap.parse_args()

    bot = PartsBot(margen=args.margen)

    if args.marcas:
        print(tabla(bot.catalogo.marcas(), ["marca", "modelos", "piezas"]))
        return 0

    if args.modelos:
        print(tabla(bot.catalogo.modelos(args.modelos), ["modelo", "desde", "hasta", "piezas"]))
        return 0

    if args.numero:
        r = bot.cotejar(args.numero)
        print(f"Número: {r['numero']}")
        print(f"Precio USD: {r['precio_usd'] if r['precio_usd'] is not None else 'n/d'}")
        print(f"Marcas: {', '.join(r['marcas']) or 'n/d'}")
        print(f"Reemplazos: {', '.join(r['reemplazos']) or 'ninguno'}")
        print(f"Versiones compatibles: {r['total_versiones']}")
        print(tabla(r["compatibilidades"], ["marca", "modelo", "desde", "hasta"]))
        return 0

    if args.confirmados or args.bulk:
        import confirmar
        filas = confirmar.listar(args.marca, args.modelo, args.anio, args.sistema,
                                 solo_confirmados=True)
        print(f"\n{len(filas)} número(s) confirmado(s) por {confirmar.MINIMO}+ plataformas\n")
        print(tabla([{"numero": f["numero"], "nombre": (f.get("nombre") or "")[:34],
                      "n": f["n"],
                      "plataformas": ", ".join(f["plataformas"])[:70]} for f in filas],
                    ["numero", "nombre", "n", "plataformas"]))
        if args.bulk:
            destino = confirmar.exportar_bulk(args.bulk, args.marca, args.modelo,
                                              args.anio, args.sistema, cliente=bot.cass)
            print(f"\nBulk: {destino}")
        return 0

    if args.ficha:
        if not args.marca:
            print("La ficha necesita --marca")
            return 2
        import ficha as motor
        items = motor.construir(bot, args.marca, args.anio, args.modelo, args.ficha,
                                incluir_web=args.web, max_verificar=args.limite)
        print(f"\nFicha {args.marca} {args.modelo or ''} {args.anio or ''} · {args.ficha}")
        print(motor.resumen(items))
        print(tabla([i.fila() for i in items],
                    ["numero", "descripcion", "oe_usd", "oem_usd", "am_usd",
                     "verificado", "evidencia"]))
        if args.excel:
            destino = motor.exportar(items, args.excel, args.marca, args.anio,
                                     args.modelo, args.ficha)
            print(f"\nExcel: {destino}")
        return 0

    if not args.marca:
        ap.print_help()
        return 2

    piezas = bot.buscar(args.marca, args.modelo, args.sistema, args.anio, args.limite,
                        incluir_web=args.web)
    filas = [p.fila(args.margen) for p in piezas]
    print(f"\n{args.marca} {args.modelo or ''} {args.anio or ''} — {len(filas)} pieza(s)"
          f"{' · sistema ' + args.sistema if args.sistema else ''}\n")
    print(tabla(filas, ["numero", "descripcion", "sistema", "fob_usd", "venta_usd", "stock", "versiones"]))

    if args.csv:
        destino = PartsBot.exportar_csv(piezas, args.csv, args.margen)
        print(f"\nCSV: {destino}")

    if args.excel:
        from lista import exportar_libro
        destino = exportar_libro(bot, args.marca, args.modelo, args.sistema, args.anio,
                                 incluir_web=args.web, destino=args.excel,
                                 enriquecer=args.limite)
        print(f"\nExcel: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
