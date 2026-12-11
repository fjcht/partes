"""Genera el estudio de vehículos chinos vendidos en Venezuela.

Salida:
  Resultados\\Vehiculos_chinos_Venezuela.xlsx
  Resultados\\Vehiculos_chinos_Venezuela.md

Solo se afirma lo que tiene fuente. Lo que no se pudo verificar va marcado.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

DESTINO = Path(r"C:\Users\chiri\Desktop\partes\Resultados")

VERDE = "C7FF35"
GRAFITO = "171C20"

# marca, origen, año llegada, modelos, representante, unidades 2026, prioridad, fuente
FILAS = [
    ("JAC", "China (Hefei, Anhui)", "~2004 (más de 20 años)",
     "Arena, La Venezolana (pickup), SUVs, camiones",
     "JAC Motors Venezuela · ensambla en Yaritagua, Yaracuy (Autopartes Lara)",
     20024, "Alta",
     "Cavenez ene-oct 2026 (20.024 uds, líder); El Siglo «más de 20 años de presencia»"),
    ("Chery", "China (Wuhu, Anhui)", "2006 (mayo)",
     "QQ, Arauca, X1, A1, A3, A5, Tiggo, Orinoco, Face",
     "Iksan Motors (etapa nueva) · planta ZGT Las Tejerías, Aragua (2011)",
    0, "Alta",
     "Oreanda News 2011; Autodato 2014 (21.400 importados, 30.000 producidos); "
     "Cavenez 2026 no la lista entre las 10 primeras"),
    ("Changan", "China (Chongqing)", "2020",
     "Sedanes económicos, pickups, CS55 Plus",
     "Grupo APB",
    3738, "Alta",
     "Cavenez ene-oct 2026 (3.738 uds, 3.º lugar); Caracas Digital 2024"),
    ("Foton", "China (Pekín)", "Sin verificar",
     "Camiones de carga, vehículos comerciales",
     "Sin verificar",
    2042, "Alta",
     "Cavenez ene-oct 2026 (2.042 uds, 5.º lugar); Bancaynegocios oct 2026"),
    ("DFSK", "China (Chongqing)", "Sin verificar",
     "Sedanes, SUVs, pickups, eléctricos de carga",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026 (marcas 0 km en Venezuela)"),
    ("Jetour", "China (Wuhu, Anhui)", "Sin verificar",
     "SUVs",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026"),
    ("Bestune", "China (Changchun)", "Sin verificar",
     "SUVs premium turbo",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026"),
    ("Geely", "China (Hangzhou)", "Sin verificar",
     "Coolray, Emgrand, sedanes",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026; autoschinosve/ricardocars 2026"),
    ("Kaiyi", "China (Yibin)", "Sin verificar",
     "SUVs compactas",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026"),
    ("Forthing", "China (Liuzhou)", "Sin verificar",
     "SUVs medianas",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026"),
    ("Karry", "China (Wuhu, Anhui)", "Sin verificar",
     "Vans comerciales, camiones doble cabina",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026"),
    ("RELY", "China (Wuhu, Anhui)", "Sin verificar",
     "Pickups 4x4",
     "Sin verificar", None, "Media",
     "Autoschinosve 2026"),
    ("GWM (Haval, Tank, Poer)", "China (Baoding)", "2025 (lanzamiento)",
     "Haval, Tank, Poer",
     "18 concesionarios a oct 2026",
    0, "Media",
     "YouTube Nelin Escalante «lanzan en Venezuela GWM»; ricardocars oct 2026"),
    ("MG", "China (Shanghái, SAIC)", "Sin verificar",
     "SUVs y deportivos",
     "19 concesionarios a oct 2026",
    0, "Media",
     "Ricardocars oct 2026"),
    ("BAIC", "China (Pekín)", "2025",
     "SUVs",
     "10 concesionarios a sep 2026",
    0, "Media",
     "Ricardocars oct 2026 (llegada 2025)"),
    ("BYD", "China (Shenzhen)", "Sin verificar",
     "Dolphin Mini, eléctricos e híbridos",
     "Integral Group (Caracas)",
    0, "Media",
     "Ricardocars oct 2026"),
    ("GAC", "China (Cantón)", "Sin verificar",
     "SUVs",
     "Sin verificar", None, "Baja",
     "Mencionada en el panorama de marcas chinas 2026; sin año verificado"),
    ("Omoda", "China (Wuhu, Anhui)", "Sin verificar",
     "Omoda 5",
     "Sin verificar", None, "Baja",
     "Mencionada en el panorama 2026; sin año verificado"),
    ("Jaecoo", "China (Wuhu, Anhui)", "Sin verificar",
     "SUVs",
     "Sin verificar", None, "Baja",
     "Mencionada en el panorama 2026; sin año verificado"),
]

FUENTES = [
    ("Cavenez ene-oct 2026 (ranking de marcas)",
     "https://blog.fullcarro.com/ven/actualidad/carros-mas-vendidos-venezuela-2026-cavenez/"),
    ("Cavenez cierre 2026 (~65.000 unidades, 60-70% chino)",
     "https://contrapunto.com/economia/empresas/sector-automotriz-espera-cerrar-2026-con-la-venta-de-mas-de-60-mil-vehiculos/"),
    ("Marcas chinas 0 km en Venezuela 2026",
     "https://autoschinosve.com/blog/todas-las-marcas-chinas-que-venden-vehiculos-nuevos-en-venezuela-2026.html"),
    ("Red de concesionarios, garantías y llegada de BAIC 2025",
     "https://ricardocars.com/marcas-carros-chinos-venezuela/"),
    ("Chery: llegada 2006, planta ZGT 2011, 21.400 importados",
     "https://www.oreanda-news.com/en/promyshlennost/article589076/"),
    ("Chery: 13.000 unidades adicionales 2014",
     "https://www.autodato.com/venezuela-el-gobierno-importara-13-mil-unidades-de-chery"),
    ("15 marcas chinas activas en 2024",
     "https://caracasdigital.com/negocios-y-mercadeo/changan-auto-tiene-como-objetivo-mantener-su-liderazgo/"),
    ("JAC: más de 20 años en el país",
     "https://www.facebook.com/elsiglo/ (El Siglo, video)"),
]


def _cabecera(ws, titulos, anchos):
    ws.append(titulos)
    for i, (t, a) in enumerate(zip(titulos, anchos), start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color=GRAFITO, name="DejaVu Sans", size=10)
        c.fill = PatternFill("solid", fgColor=VERDE)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "A2"


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    ws = wb.active
    ws.title = "Vehículos"
    _cabecera(ws, ["Marca", "Origen", "Año de llegada", "Modelos vistos en Venezuela",
                   "Representante / ensamblaje", "Unidades 2026 (ene-oct)",
                   "Prioridad repuestos", "Fuente"],
              (24, 24, 22, 44, 44, 14, 12, 62))
    for f in FILAS:
        ws.append(list(f))

    pr = wb.create_sheet("Por prioridad")
    _cabecera(pr, ["Prioridad", "Marca", "Año de llegada", "Unidades 2026", "Por qué"],
              (12, 24, 22, 14, 70))
    razones = {
        "Alta": "Volumen alto en circulación o flota vieja con demanda de repuestos.",
        "Media": "Marca activa con red propia; demanda creciente.",
        "Baja": "Presencia sin año ni volumen verificado.",
    }
    for prio in ("Alta", "Media", "Baja"):
        for f in FILAS:
            if f[6] == prio:
                pr.append([prio, f[0], f[2], f[5] if f[5] else "s/d", razones[prio]])

    fu = wb.create_sheet("Fuentes")
    _cabecera(fu, ["Dato", "URL"], (56, 96))
    for d, u in FUENTES:
        fu.append([d, u])

    ruta_xlsx = DESTINO / "Vehiculos_chinos_Venezuela.xlsx"
    wb.save(ruta_xlsx)

    # ---------------------------------------------------------------- Markdown
    lineas = [
        "# Vehículos chinos vendidos en Venezuela",
        "",
        "Estudio para decidir qué repuestos buscar. Datos a diciembre de 2026.",
        "Solo se afirma lo que tiene fuente; lo no verificado va marcado.",
        "",
        "## Contexto del mercado",
        "",
        "- 2026 cierra con unos **65.000 vehículos nuevos** vendidos (Cavenez), casi el doble que 2025.",
        "- Las marcas chinas concentran entre **60 % y 70 %** del mercado.",
        "- **JAC lidera** con 20.024 unidades entre enero y octubre: casi 4 de cada 10 carros nuevos.",
        "- El parque automotor tiene **3,5 millones de vehículos con 22 años de edad promedio**: "
        "ahí está el negocio de repuestos, no solo en los 0 km.",
        "",
        "## Marcas y año de llegada",
        "",
        "| Marca | Año de llegada | Unidades 2026 | Prioridad |",
        "|---|---|---|---|",
    ]
    for f in FILAS:
        lineas.append(f"| {f[0]} | {f[2]} | {f[5] if f[5] else 's/d'} | {f[6]} |")

    lineas += [
        "",
        "## Prioridad alta (buscar repuestos ya)",
        "",
        "1. **JAC** — 20.024 unidades ene-oct 2026, ensambla en Yaritagua y lleva más de 20 años. "
        "Es la que más repuestos va a mover.",
        "2. **Chery** — llegó en 2006, ensambló en Las Tejerías desde 2011, 21.400 importados y "
        "30.000 producidos a 2014. Es la flota vieja que hoy pide motor, distribución y frenos.",
        "3. **Changan** — 3.738 unidades, tercera del ranking, con red del Grupo APB.",
        "4. **Foton** — 2.042 unidades, quinta del ranking, fuerte en camiones.",
        "",
        "## Fuentes",
        "",
    ]
    for d, u in FUENTES:
        lineas.append(f"- {d}: {u}")

    (DESTINO / "Vehiculos_chinos_Venezuela.md").write_text(
        "\n".join(lineas) + "\n", encoding="utf-8")

    print("xlsx:", ruta_xlsx)
    print("md:", DESTINO / "Vehiculos_chinos_Venezuela.md")


if __name__ == "__main__":
    main()
