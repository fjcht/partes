"""Pipeline automático: una orden y sale la lista completa.

No hay botones ni pasos manuales. Se le dice el vehículo y el motor, y el bot
hace todo lo que hemos construido, en este orden:

  1. Freewai   — número + motores + modelos, por código de motor
  2. Web       — lo que Freewai no tiene, buscado en Google
  3. Ojos      — OCR sobre las fotos de las páginas, para los que faltan
  4. Corrobora — cada número se confirma en la web y se cuentan los sitios
  5. Excel     — una sola hoja con todo, coloreada por origen

Si Google pide captcha, no se detiene: sigue con Freewai y deja marcado lo que
quedó sin corroborar, para que la corrida nunca se pierda entera.

Uso:
    python auto.py --marca CHERY --modelo X1 --motor SQR473
    python auto.py --marca CHERY --modelo X1 --motor SQR473 --sistema "tren motriz"
    python auto.py --marca CHERY --modelo X1 --motor SQR473 --todo
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import cascada
import cobertura
import freewai
import webpartes as W

SALIDA = Path(__file__).resolve().parent.parent / "Resultados"


@dataclass
class Resumen:
    sistema: str
    piezas: int = 0
    freewai: int = 0
    web: int = 0
    sin_numero: int = 0
    corroborados: int = 0
    con_ojos: int = 0
    segundos: float = 0.0


def sistemas_a_correr(grupo: str | None, todo: bool) -> list[str]:
    """Qué sistemas recorrer según lo pedido."""
    if todo:
        salida: list[str] = []
        for sub in W.GRUPOS.values():
            for s in sub:
                if s not in salida:
                    salida.append(s)
        return salida
    if grupo:
        norm = W.normalizar_sistema(grupo) or grupo
        if norm in W.GRUPOS:
            return list(W.GRUPOS[norm])
        return [norm]
    return list(W.GRUPOS["bahia de motor"]) + list(W.GRUPOS["tren motriz"])


def correr_sistema(marca: str, modelo: str | None, anio: int | None,
                   sistema: str, motor: str, usar_web: bool = True,
                   usar_ojos: bool = True, perfil: str | None = "auto",
                   visible: bool = False, espera: int = 180,
                   minimo_sitios: int = 1, log=None,
                   anios_txt: str = "", chinas: bool = False,
                   corroborar: bool = True
                   ) -> tuple[list[cascada.Fila], Resumen]:
    """Corre la cascada completa para un sistema."""
    inicio = time.time()
    r = Resumen(sistema=sistema)

    def progreso(etapa, i, total, url):
        if log:
            log(f"    {etapa:14} {i}/{total} {url[-46:]}")

    try:
        filas = cascada.construir(
            marca, modelo, anio, sistema, motor,
            usar_web=usar_web, perfil=perfil, visible=visible,
            espera=espera, progreso=progreso,
            corroborar_web=corroborar, minimo_sitios=minimo_sitios,
            chinas=chinas)
    except Exception as exc:
        if log:
            log(f"    [aviso] {type(exc).__name__}: {str(exc)[:70]}")
        filas = cascada.construir(
            marca, modelo, anio, sistema, motor,
            usar_web=False, perfil=perfil, visible=visible,
            espera=espera, progreso=progreso, corroborar_web=False)

    # Ojos: leer las fotos de las páginas de las piezas que quedaron sin número.
    # Esas filas no traen URL, así que primero se busca la pieza en la web y
    # luego se leen las fotos de los primeros resultados.
    if usar_ojos:
        faltan = [f for f in filas if not f.numero]
        for f in faltan:
            urls: list[str] = []
            if f.url:
                urls = [f.url]
            else:
                try:
                    import google as motor_google
                    consulta = " ".join(
                        x for x in [marca, modelo or "", f.pieza] if x)
                    resultados = motor_google.buscar(
                        consulta, limite=4, perfil=perfil, visible=visible,
                        espera=espera)
                    urls = [r.url for r in resultados][:3]
                except Exception:
                    urls = []
            for url in urls:
                try:
                    import ojos
                    lecturas = ojos.leer_pagina_con_manos(
                        url, limite=4, scroll=2, visible=visible,
                        perfil=perfil)
                except Exception:
                    lecturas = []
                if lecturas:
                    f.numero = lecturas[0].numero
                    f.origen = cascada.ORIGEN_WEB
                    f.url = url
                    f.nota = "leído con OCR en la foto"
                    f.corroborado = "no"
                    r.con_ojos += 1
                    if log:
                        log(f"    ojos: {f.pieza} -> {f.numero}")
                    break

    # Años a los que sirve el número: el rango barrido de la etapa. Es lo que
    # se necesita para saber hasta qué año vale cada número.
    for f in filas:
        if not f.anios:
            f.anios = anios_txt

    r.piezas = len(filas)
    r.freewai = sum(1 for f in filas if f.origen == cascada.ORIGEN_FREEWAI)
    r.web = sum(1 for f in filas if f.origen == cascada.ORIGEN_WEB)
    r.sin_numero = sum(1 for f in filas if f.origen == cascada.ORIGEN_SIN)
    r.corroborados = sum(1 for f in filas if f.corroborado == "sí")
    r.segundos = time.time() - inicio
    return filas, r


def exportar_todo(resultados: dict[str, list[cascada.Fila]],
                  resumenes: list[Resumen], destino: Path,
                  marca: str, modelo: str | None, motor: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    verde = PatternFill("solid", fgColor="C7FF35")
    colores = {cascada.ORIGEN_FREEWAI: "E8F5D0",
               cascada.ORIGEN_WEB: "FFF3CC",
               cascada.ORIGEN_SIN: "F2D7D5"}

    ws = wb.active
    ws.title = "Lista"
    titulos = ["Sistema", "Pieza", "Número de parte", "Años", "Modelos",
               "Motores", "Corroborado", "Sitios", "Nombre", "Origen",
               "URL", "Nota"]
    anchos = [18, 28, 22, 14, 38, 22, 12, 8, 38, 12, 50, 32]
    ws.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="171C20", name="DejaVu Sans", size=10)
        c.fill = verde
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"

    for sistema, filas in resultados.items():
        for f in filas:
            d = f.fila()
            ws.append([sistema, d["pieza"], d["numero"], d["anios"],
                       d["modelos"], d["motores"], d["corroborado"],
                       d["sitios_web"], d["nombre"], d["origen"],
                       d["url"], d["nota"]])
            relleno = colores.get(f.origen)
            if relleno:
                for col in range(1, len(titulos) + 1):
                    ws.cell(row=ws.max_row, column=col).fill = PatternFill(
                        "solid", fgColor=relleno)

    ws2 = wb.create_sheet("Resumen")
    cab = ["Sistema", "Piezas", "Freewai", "Web", "Sin número",
           "Corroborados", "Con ojos", "Segundos"]
    ws2.append(cab)
    for c in ws2[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = verde
    for i, a in enumerate([22, 9, 10, 8, 12, 13, 10, 10], start=1):
        ws2.column_dimensions[get_column_letter(i)].width = a
    for r in resumenes:
        ws2.append([r.sistema, r.piezas, r.freewai, r.web, r.sin_numero,
                    r.corroborados, r.con_ojos, round(r.segundos, 1)])
    ws2.append(["TOTAL", sum(r.piezas for r in resumenes),
                sum(r.freewai for r in resumenes),
                sum(r.web for r in resumenes),
                sum(r.sin_numero for r in resumenes),
                sum(r.corroborados for r in resumenes),
                sum(r.con_ojos for r in resumenes),
                round(sum(r.segundos for r in resumenes), 1)])

    # Hoja «Solo números»: lo único que se necesita para el bulk de Casschoice.
    # Una fila por número, sin repetir, con la pieza y si está corroborado.
    ws4 = wb.create_sheet("Solo numeros", 1)
    cab4 = ["Número de parte", "Pieza", "Años", "Modelos", "Motores",
            "Corroborado"]
    ws4.append(cab4)
    for c in ws4[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = verde
    for i, a in enumerate([24, 30, 14, 40, 22, 12], start=1):
        ws4.column_dimensions[get_column_letter(i)].width = a
    ws4.freeze_panes = "A2"

    vistos: set[str] = set()
    for sistema, filas in resultados.items():
        for f in filas:
            if not f.numero:
                continue
            clave = f.numero.upper().replace("-", "")
            if clave in vistos:
                continue
            vistos.add(clave)
            ws4.append([f.numero, f.pieza, f.anios,
                        ", ".join(f.modelos), ", ".join(f.motores),
                        f.corroborado])

    ws3 = wb.create_sheet("Ficha")
    ws3.append(["Dato", "Valor"])
    for c in ws3[1]:
        c.font = Font(bold=True, color="171C20")
        c.fill = verde
    ws3.column_dimensions["A"].width = 30
    ws3.column_dimensions["B"].width = 60
    ficha = cobertura.ficha(marca, modelo)
    for k, v in [("Marca", marca), ("Modelo", modelo or "todos"),
                 ("Motor", motor),
                 ("Años del modelo en Venezuela",
                  f"{ficha.get('desde')}-{ficha.get('hasta')}"
                  if ficha.get("conocido") else ficha.get("nota", "")),
                 ("Sistemas", len(resultados)),
                 ("Piezas", sum(r.piezas for r in resumenes))]:
        ws3.append([k, v])

    wb.save(destino)

    # Lista plana para pegar en el bulk de Casschoice: un número por línea,
    # sin repetir. Se compara sin guiones porque 473H1007060 y 473H-1007060
    # son el mismo número y en el bulk se cargaría dos veces.
    plano = destino.with_suffix(".txt")
    unicos: list[str] = []
    vistos_txt: set[str] = set()
    for sistema, filas in resultados.items():
        for f in filas:
            if not f.numero:
                continue
            clave = f.numero.upper().replace("-", "").replace(" ", "")
            if clave in vistos_txt:
                continue
            vistos_txt.add(clave)
            unicos.append(f.numero)
    with open(plano, "w", encoding="utf-8") as fh:
        for numero in unicos:
            fh.write(numero + "\n")
    return destino


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        description="Pipeline automático: Freewai → web → ojos → corroborar")
    ap.add_argument("--marca", required=True)
    ap.add_argument("--modelo")
    ap.add_argument("--anio", type=int)
    ap.add_argument("--motor", help="código de motor (SQR473)")
    ap.add_argument("--todos-motores", action="store_true",
                    help="recorrer todos los motores del catálogo Freewai")
    ap.add_argument("--sistema", help="un sistema o un grupo")
    ap.add_argument("--todo", action="store_true",
                    help="todos los sistemas de bahía de motor y tren motriz")
    ap.add_argument("--desde", type=int, help="primer año a barrer")
    ap.add_argument("--hasta", type=int, help="último año a barrer")
    ap.add_argument("--etapas", action="store_true",
                    help="dos etapas: hasta 2016 y de 2016 en adelante")
    ap.add_argument("--corte", type=int, default=2016,
                    help="año de corte entre etapas (por defecto 2016)")
    ap.add_argument("--sin-web", action="store_true")
    ap.add_argument("--sin-ojos", action="store_true")
    ap.add_argument("--sin-corroborar", action="store_true",
                    help="no confirmar los números en tiendas ni buscadores")
    ap.add_argument("--perfil", default="auto")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--espera", type=int, default=180)
    ap.add_argument("--minimo-sitios", type=int, default=1)
    ap.add_argument("--chinas", action="store_true",
                    help="confirmar también en tiendas chinas (Alibaba, Amayama)")
    ap.add_argument("--excel")
    args = ap.parse_args()

    sistemas = sistemas_a_correr(args.sistema, args.todo)

    motores = (list(freewai.MOTORES) if args.todos_motores
               else [args.motor.upper()] if args.motor else [])
    if not motores:
        print("Indica --motor SQR473 o --todos-motores")
        return 1

    # Etapas por año: hasta el corte, y del corte en adelante
    if args.etapas:
        ficha = cobertura.ficha(args.marca, args.modelo)
        piso = args.desde or (ficha.get("desde") if ficha.get("conocido") else 2003)
        techo = args.hasta or (ficha.get("hasta") if ficha.get("conocido") else 2024)
        etapas = [(piso, args.corte), (args.corte, techo)]
        # Si el modelo termina antes del corte, la segunda etapa no existe
        etapas = [(d, h) for d, h in etapas if d is None or h is None or d < h]
        if not etapas:
            etapas = [(piso, techo)]
    else:
        etapas = [(args.desde, args.hasta)]

    print(f"\n{args.marca} {args.modelo or ''} · "
          f"{len(motores)} motor(es): {', '.join(motores)}")
    print(f"{len(sistemas)} sistema(s) · {len(etapas)} etapa(s)\n")

    rutas: list[Path] = []
    for numero_etapa, (desde, hasta) in enumerate(etapas, 1):
        etiqueta = f"{desde}-{hasta}" if desde or hasta else "sin_anios"
        print(f"=== Etapa {numero_etapa}/{len(etapas)}: {etiqueta} ===\n",
              flush=True)

        resultados: dict[str, list[cascada.Fila]] = {}
        resumenes: list[Resumen] = []

        for motor in motores:
            for i, sistema in enumerate(sistemas, 1):
                print(f"[{i}/{len(sistemas)}] {motor} · {sistema}", flush=True)
                filas, r = correr_sistema(
                    args.marca, args.modelo, desde, sistema, motor,
                    usar_web=not args.sin_web, usar_ojos=not args.sin_ojos,
                    perfil=args.perfil, visible=args.visible,
                    espera=args.espera,
            minimo_sitios=args.minimo_sitios,
            anios_txt=etiqueta, chinas=args.chinas,
            corroborar=not args.sin_corroborar,
            log=lambda m: print(m, flush=True))
                resultados[f"{motor} · {sistema}"] = filas
                resumenes.append(r)
                print(f"    -> {r.piezas} piezas: {r.freewai} freewai, "
                      f"{r.web} web, {r.sin_numero} sin número, "
                      f"{r.corroborados} corroborados ({r.segundos:.0f}s)\n",
                      flush=True)

        if args.excel:
            base = Path(args.excel)
            # Con una sola etapa se respeta el nombre pedido; con varias se
            # añade el rango para no sobrescribir.
            destino = (base.with_name(f"{base.stem}_{etiqueta}{base.suffix}")
                       if len(etapas) > 1 else base)
        else:
            destino = SALIDA / (f"AUTO_{args.marca}_{args.modelo or 'todos'}_"
                                f"{etiqueta}.xlsx")
        rutas.append(exportar_todo(resultados, resumenes, destino, args.marca,
                                   args.modelo, ", ".join(motores)))

        total = sum(r.piezas for r in resumenes)
        print(f"ETAPA {etiqueta}: {total} pieza(s) · "
              f"{sum(r.freewai for r in resumenes)} freewai · "
              f"{sum(r.web for r in resumenes)} web · "
              f"{sum(r.sin_numero for r in resumenes)} sin número · "
              f"{sum(r.corroborados for r in resumenes)} corroborados")
        print(f"Excel: {rutas[-1]}\n", flush=True)

    print("Listo.")
    for ruta in rutas:
        print(f"  {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
