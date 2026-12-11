"""Servidor web local del bot de repuestos (solo librería estándar).

Arranca en http://localhost:8077 y sirve una página para buscar por marca,
modelo y sistema, más una API JSON y descarga de CSV.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from nucleo import PartsBot
from sistemas import sistemas_disponibles
from chinas import es_china
from lista import exportar_libro
import confirmar

PUERTO = 8090
BOT = PartsBot()

PAGINA = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FCH AutoLab · Buscador de repuestos</title>
<style>
  :root{--grafito:#171C20;--blanco:#F4F5F5;--acero:#6B7278;--lima:#C7FF35}
  *{box-sizing:border-box}
  body{margin:0;background:var(--grafito);color:var(--blanco);
       font-family:"DejaVu Sans",Segoe UI,sans-serif}
  header{padding:22px 26px;border-bottom:1px solid #2a3137;display:flex;
         align-items:center;gap:14px;flex-wrap:wrap}
  header h1{font-size:19px;margin:0;letter-spacing:.4px}
  header span{color:var(--lima);font-size:12px;letter-spacing:1.4px;text-transform:uppercase}
  main{padding:22px 26px;max-width:1280px}
  form{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-bottom:18px}
  label{display:flex;flex-direction:column;gap:5px;font-size:11px;color:var(--acero);
        text-transform:uppercase;letter-spacing:.8px}
  input,select{background:#1f262b;border:1px solid #333c43;color:var(--blanco);
        padding:9px 11px;border-radius:3px;font-size:14px;min-width:170px}
  input:focus,select:focus{outline:none;border-color:var(--lima)}
  button{background:var(--lima);color:var(--grafito);border:0;padding:10px 18px;
         font-weight:700;border-radius:3px;cursor:pointer;font-size:14px}
  button.sec{background:transparent;color:var(--lima);border:1px solid var(--lima)}
  #estado{color:var(--acero);font-size:13px;margin:10px 0 14px;min-height:18px}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th{text-align:left;color:var(--lima);font-size:11px;text-transform:uppercase;
     letter-spacing:.7px;border-bottom:1px solid #333c43;padding:8px 7px;position:sticky;top:0;
     background:var(--grafito)}
  td{padding:7px;border-bottom:1px solid #232a30;vertical-align:top}
  tr:hover td{background:#1d2429}
  .num{font-family:Consolas,monospace;color:var(--lima);white-space:nowrap}
  .ver{text-align:center;font-weight:700}
  .wrap{max-height:66vh;overflow:auto;border:1px solid #232a30;border-radius:4px}
  .pill{display:inline-block;background:#232a30;color:var(--acero);border-radius:10px;
        padding:1px 8px;font-size:11px;margin:1px 2px 1px 0}
  .vacio{color:var(--acero);padding:26px 0}
</style>
</head>
<body>
<header>
  <h1>FCH AutoLab · Buscador de repuestos</h1>
  <span>CassChoice + catálogo local</span>
</header>
<main>
  <form id="f">
    <label>Marca<select id="marca" required></select></label>
    <label>Modelo<select id="modelo"><option value="">Todos</option></select></label>
    <label>Año<input id="anio" type="number" min="1980" max="2030" placeholder="opcional"></label>
    <label>Sistema<select id="sistema"></select></label>
    <label style="flex-direction:row;align-items:center;gap:7px;text-transform:none;font-size:13px;color:var(--blanco)">
      <input type="checkbox" id="chinas" checked style="min-width:auto;width:16px;height:16px;accent-color:#C7FF35">
      Solo marcas chinas
    </label>
    <label style="flex-direction:row;align-items:center;gap:7px;text-transform:none;font-size:13px;color:var(--blanco)">
      <input type="checkbox" id="web" style="min-width:auto;width:16px;height:16px;accent-color:#C7FF35">
      Buscar en web (bajo pedido)
    </label>
    <button type="submit">Buscar</button>
    <button type="button" class="sec" id="csv">Descargar CSV</button>
    <button type="button" class="sec" id="excel">Lista Excel</button>
    <button type="button" class="sec" id="excelver">Lista + verificar</button>
    <button type="button" class="sec" id="ficha">Ficha verificada</button>
    <button type="button" class="sec" id="fichax">Ficha Excel</button>
    <button type="button" class="sec" id="web">Buscar en Google</button>
    <button type="button" class="sec" id="webx">Google Excel</button>
  </form>
  <div id="estado">Elige marca y modelo para empezar.</div>
  <div class="wrap"><table id="t"><thead></thead><tbody></tbody></table></div>
</main>
<script>
const $ = id => document.getElementById(id);
const sistemas = __SISTEMAS__;
let ultima = [];

async function json(url){ const r = await fetch(url); return r.json(); }

async function init(){
  await cargarMarcas();
  $('sistema').innerHTML = '<option value="">Todos</option>' +
    sistemas.map(s => `<option value="${s}">${s}</option>`).join('');
  await cargarModelos();
}

async function cargarMarcas(){
  const soloChinas = $('chinas').checked ? '?chinas=1' : '';
  const marcas = await json('/api/marcas' + soloChinas);
  const todas = $('chinas').checked
    ? '<option value="TODAS">TODAS las marcas chinas</option>' : '';
  $('marca').innerHTML = todas + marcas.map(m => `<option value="${m.marca}">${m.marca} (${m.modelos})</option>`).join('');
}

$('chinas').addEventListener('change', async () => { await cargarMarcas(); await cargarModelos(); });

async function cargarModelos(){
  const marca = $('marca').value;
  if (marca === 'TODAS') {
    $('modelo').innerHTML = '<option value="">Todos</option>';
    return;
  }
  const modelos = await json('/api/modelos?marca=' + encodeURIComponent(marca));
  $('modelo').innerHTML = '<option value="">Todos</option>' +
    modelos.map(m => `<option value="${m.modelo}">${m.modelo} (${m.desde||'?'}-${m.hasta||'?'})</option>`).join('');
}

$('marca').addEventListener('change', cargarModelos);

$('f').addEventListener('submit', async e => {
  e.preventDefault();
  const p = new URLSearchParams({marca:$('marca').value, modelo:$('modelo').value,
                                 sistema:$('sistema').value, anio:$('anio').value,
                                 web:$('web').checked ? 1 : 0});
  $('estado').textContent = $('web').checked
    ? 'Consultando CassChoice y la web…' : 'Consultando CassChoice…';
  const data = await json('/api/buscar?' + p.toString());
  ultima = data.piezas;
  pintar(data);
});

$('csv').addEventListener('click', () => {
  const p = new URLSearchParams({marca:$('marca').value, modelo:$('modelo').value,
                                 sistema:$('sistema').value, anio:$('anio').value,
                                 web:$('web').checked ? 1 : 0});
  window.location = '/api/csv?' + p.toString();
});

$('excel').addEventListener('click', () => {
  const p = new URLSearchParams({marca:$('marca').value, modelo:$('modelo').value,
                                 sistema:$('sistema').value, anio:$('anio').value,
                                 web:$('web').checked ? 1 : 0});
  $('estado').textContent = 'Generando libro Excel…';
  window.location = '/api/lista?' + p.toString();
});

$('excelver').addEventListener('click', () => {
  const p = new URLSearchParams({marca:$('marca').value, modelo:$('modelo').value,
                                 sistema:$('sistema').value, anio:$('anio').value,
                                 web:$('web').checked ? 1 : 0, verificar:1});
  $('estado').textContent = 'Verificando en CassChoice… puede tardar varios minutos.';
  window.location = '/api/lista?' + p.toString();
});

function paramsFicha(){
  return new URLSearchParams({marca:$('marca').value, modelo:$('modelo').value,
                              sistema:$('sistema').value, anio:$('anio').value,
                              web:$('web').checked ? 1 : 0});
}

$('ficha').addEventListener('click', async () => {
  if(!$('sistema').value){ $('estado').textContent = 'Elige un sistema para la ficha.'; return; }
  $('estado').textContent = 'Armando ficha y verificando números…';
  const data = await json('/api/ficha?' + paramsFicha().toString());
  pintarFicha(data);
});

$('fichax').addEventListener('click', () => {
  if(!$('sistema').value){ $('estado').textContent = 'Elige un sistema para la ficha.'; return; }
  $('estado').textContent = 'Generando ficha Excel...';
  window.location = '/api/ficha.xlsx?' + paramsFicha().toString();
});

$('web').addEventListener('click', async () => {
  if(!$('sistema').value){ $('estado').textContent = 'Elige un sistema para buscar en Google.'; return; }
  $('estado').textContent = 'Buscando en Google con tu Chrome... puede tardar 1-2 minutos.';
  const data = await json('/api/web?' + paramsFicha().toString());
  pintarWeb(data);
});

$('webx').addEventListener('click', () => {
  if(!$('sistema').value){ $('estado').textContent = 'Elige un sistema para buscar en Google.'; return; }
  $('estado').textContent = 'Generando Excel desde Google...';
  window.location = '/api/web.xlsx?' + paramsFicha().toString();
});

function pintarWeb(data){
  const cols = ['Número','Nombre','Sistema','Años','Modelos','Sitios','Fuentes','En CassChoice','URL'];
  $('t').querySelector('thead').innerHTML = '<tr>' + cols.map(c=>`<th>${c}</th>`).join('') + '</tr>';
  if(!data.items.length){
    $('t').querySelector('tbody').innerHTML = '<tr><td colspan="9" class="vacio">Sin resultados.</td></tr>';
    $('estado').textContent = data.aviso || 'Sin resultados en Google.';
    return;
  }
  $('t').querySelector('tbody').innerHTML = data.items.map(p => `<tr>
    <td class="num">${p.numero}</td>
    <td>${p.nombre}</td>
    <td>${p.sistema}</td>
    <td>${p.anios}</td>
    <td>${(p.modelos||[]).map(m=>`<span class="pill">${m}</span>`).join('')}</td>
    <td class="ver">${p.sitios}</td>
    <td>${p.fuentes}</td>
    <td>${p.en_casschoice}</td>
    <td>${p.url ? `<a href="${p.url}" target="_blank" style="color:#6B7278">ver</a>` : ''}</td>
  </tr>`).join('');
  $('estado').textContent = `${data.items.length} número(s) desde Google · ${data.segundos}s${data.aviso ? ' · ' + data.aviso : ''}`;
}

function pintarFicha(data){
  const cols = ['Número','Descripción','OE USD','OEM USD','AM USD','Verificado','Evidencia','Modelos','Origen'];
  $('t').querySelector('thead').innerHTML = '<tr>' + cols.map(c=>`<th>${c}</th>`).join('') + '</tr>';
  if(!data.items.length){
    $('t').querySelector('tbody').innerHTML = '<tr><td colspan="9" class="vacio">Sin resultados.</td></tr>';
    $('estado').textContent = 'Sin resultados para esa combinación.';
    return;
  }
  $('t').querySelector('tbody').innerHTML = data.items.map(p => `<tr>
    <td class="num">${p.numero}</td>
    <td>${p.descripcion}</td>
    <td>${p.oe_usd ?? ''}</td>
    <td>${p.oem_usd ?? ''}</td>
    <td>${p.am_usd ?? ''}</td>
    <td class="ver">${p.verificado}</td>
    <td>${p.evidencia}</td>
    <td>${(p.modelos||[]).map(m=>`<span class="pill">${m}</span>`).join('')}</td>
    <td>${p.url ? `<a href="${p.url}" target="_blank" style="color:#6B7278">${p.origen}</a>` : p.origen}</td>
  </tr>`).join('');
  const r = data.resumen;
  $('estado').textContent = `${r.total} números · ${r.en_casschoice} en CassChoice · ${r.verificados} verificados · OE ${r.con_oe} / OEM ${r.con_oem} / AM ${r.con_am} · ${data.segundos}s`;
}

function pintar(data){
  const cols = ['Número','Descripción','Sistema','FOB USD','Venta USD','Stock','Versiones','Modelos','Origen'];
  $('t').querySelector('thead').innerHTML = '<tr>' + cols.map(c=>`<th>${c}</th>`).join('') + '</tr>';
  if(!data.piezas.length){
    $('t').querySelector('tbody').innerHTML = '<tr><td colspan="9" class="vacio">Sin resultados.</td></tr>';
    $('estado').textContent = 'Sin resultados para esa combinación.';
    return;
  }
  $('t').querySelector('tbody').innerHTML = data.piezas.map(p => `<tr>
    <td class="num">${p.numero}</td>
    <td>${p.descripcion}</td>
    <td>${p.sistema}</td>
    <td>${p.fob_usd ?? ''}</td>
    <td>${p.venta_usd ?? ''}</td>
    <td>${p.stock ?? ''}</td>
    <td class="ver">${p.versiones}</td>
    <td>${(p.modelos||[]).map(m=>`<span class="pill">${m}</span>`).join('')}</td>
    <td>${p.url ? `<a href="${p.url}" target="_blank" style="color:#6B7278">${p.origen}</a>` : p.origen}</td>
  </tr>`).join('');
  $('estado').textContent = `${data.piezas.length} pieza(s) · ${data.en_vivo} con precio en vivo · ${data.segundos}s`;
}

init();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _enviar(self, codigo: int, cuerpo: bytes, tipo: str):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json(self, datos, codigo: int = 200):
        self._enviar(codigo, json.dumps(datos, ensure_ascii=False).encode("utf-8"),
                     "application/json; charset=utf-8")

    def do_POST(self):
        partes = urllib.parse.urlparse(self.path)
        largo = int(self.headers.get("Content-Length") or 0)
        crudo = self.rfile.read(largo) if largo else b"{}"
        try:
            datos = json.loads(crudo.decode("utf-8"))
        except Exception:
            self._json({"error": "JSON inválido"}, 400)
            return

        if partes.path == "/api/evidencia":
            numero = (datos.get("numero") or "").strip()
            if not numero:
                self._json({"error": "falta numero"}, 400)
                return
            nuevas = 0
            for plat, url in (datos.get("plataformas") or {}).items():
                if confirmar.registrar(
                    numero, plat, url, datos.get("contexto", ""),
                    datos.get("consulta", ""), datos.get("marca", ""),
                    datos.get("modelo", ""), datos.get("anio"),
                    datos.get("sistema", ""), nombre=datos.get("nombre", ""),
                    nombre_en=datos.get("nombre_en", ""),
                ):
                    nuevas += 1
            if datos.get("etiqueta"):
                confirmar.marcar_etiqueta(numero, datos["etiqueta"])
            estado = confirmar.estado(numero)
            self._json({"numero": numero, "nuevas": nuevas, **estado})
            return

        self._json({"error": "ruta no encontrada"}, 404)

    def do_GET(self):
        partes = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(partes.query)

        if partes.path == "/":
            html = PAGINA.replace("__SISTEMAS__", json.dumps(sistemas_disponibles(), ensure_ascii=False))
            self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return

        if partes.path == "/api/marcas":
            marcas = BOT.catalogo.marcas()
            if q.get("chinas", ["0"])[0] in ("1", "true", "si"):
                marcas = [m for m in marcas if es_china(m["marca"])]
            self._json(marcas)
            return

        if partes.path == "/api/modelos":
            self._json(BOT.catalogo.modelos(q.get("marca", [""])[0]))
            return

        if partes.path in ("/api/buscar", "/api/csv", "/api/lista"):
            marca = q.get("marca", [""])[0]
            modelo = q.get("modelo", [""])[0] or None
            sistema = q.get("sistema", [""])[0] or None
            anio = q.get("anio", [""])[0]
            anio = int(anio) if anio.isdigit() else None
            con_web = q.get("web", ["0"])[0] in ("1", "true", "si")
            if not marca:
                self._json({"error": "falta marca"}, 400)
                return

            if partes.path == "/api/lista":
                import tempfile
                from pathlib import Path as _P
                objetivo = marca
                if marca.upper() in ("TODAS", "TODAS_CHINAS"):
                    objetivo = [m["marca"] for m in BOT.catalogo.marcas() if es_china(m["marca"])]
                tmp = _P(tempfile.gettempdir()) / f"lista_{marca}.xlsx".replace(" ", "_")
                exportar_libro(BOT, objetivo, modelo, sistema, anio,
                               incluir_web=con_web, destino=tmp,
                               verificar=q.get("verificar", ["0"])[0] in ("1", "true", "si"))
                datos = tmp.read_bytes()
                nombre = f"Lista_{marca}_{modelo or 'todos'}_{sistema or 'todos'}.xlsx".replace(" ", "_")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)
                return

            import time
            t0 = time.time()
            piezas = BOT.buscar(marca, modelo, sistema, anio, incluir_web=con_web)
            filas = [p.fila(BOT.margen) for p in piezas]

            if partes.path == "/api/csv":
                buf = io.StringIO()
                campos = list(filas[0].keys()) if filas else ["numero"]
                w = csv.DictWriter(buf, fieldnames=campos, delimiter=";")
                w.writeheader()
                w.writerows(filas)
                nombre = f"{marca}_{modelo or 'todos'}_{sistema or 'todos'}.csv".replace(" ", "_")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                cuerpo = ("\ufeff" + buf.getvalue()).encode("utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)
                return

            self._json({
                "piezas": filas,
                "en_vivo": sum(1 for p in piezas if p.en_vivo),
                "segundos": round(time.time() - t0, 1),
            })
            return

        if partes.path == "/api/cotejar":
            numero = q.get("numero", [""])[0]
            if not numero:
                self._json({"error": "falta numero"}, 400)
                return
            self._json(BOT.cotejar(numero))
            return

        if partes.path == "/api/indice":
            marca = q.get("marca", [""])[0]
            if not marca:
                self._json({"error": "falta marca"}, 400)
                return
            import indice
            self._json(indice.indexar(BOT.cass, marca))
            return

        if partes.path == "/api/indice/estado":
            import indice
            self._json(indice.estado())
            return

        if partes.path in ("/api/confirmados", "/api/bulk.xlsx", "/api/venta.csv"):
            import confirmar
            marca = q.get("marca", [""])[0]
            modelo = q.get("modelo", [""])[0] or None
            sistema = q.get("sistema", [""])[0] or None
            anio = q.get("anio", [""])[0]
            anio = int(anio) if anio.isdigit() else None
            if not marca:
                self._json({"error": "falta marca"}, 400)
                return
            if partes.path == "/api/venta.csv":
                import csv as _csv
                import io as _io
                from familias import cruce as _cruce, comparte as _comparte
                from nombres import abreviar as _abreviar
                filas_v = confirmar.listar(marca, modelo, anio, sistema, solo_confirmados=True)
                buf = _io.StringIO()
                w = _csv.writer(buf, delimiter=";", lineterminator="\r\n")
                w.writerow(["Nombre del repuesto", "Numero de parte", "Modelos que la usan"])
                for f in filas_v:
                    info = _cruce(f["numero"])
                    mods = ", ".join(info["modelos"]) or _comparte(f.get("modelo") or modelo) or "sin verificar"
                    w.writerow([_abreviar(f.get("nombre") or f.get("nombre_en") or ""), f["numero"], mods])
                datos = ("\ufeff" + buf.getvalue()).encode("utf-8")
                nombre = f"Lista_venta_{marca}_{modelo or 'todos'}.csv".replace(" ", "_")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)
                return

            if partes.path == "/api/bulk.xlsx":
                import tempfile
                from pathlib import Path as _P
                tmp = _P(tempfile.gettempdir()) / f"bulk_{marca}.xlsx".replace(" ", "_")
                confirmar.exportar_bulk(tmp, marca, modelo, anio, sistema, cliente=BOT.cass)
                datos = tmp.read_bytes()
                nombre = f"Bulk_{marca}_{modelo or 'todos'}_{sistema or 'todos'}.xlsx".replace(" ", "_")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)
                return
            self._json(confirmar.listar(marca, modelo, anio, sistema,
                                        solo_confirmados=q.get("todos", ["0"])[0] not in ("1", "si")))
            return

        if partes.path in ("/api/ficha", "/api/ficha.xlsx"):
            marca = q.get("marca", [""])[0]
            sistema = q.get("sistema", [""])[0]
            modelo = q.get("modelo", [""])[0] or None
            anio = q.get("anio", [""])[0]
            anio = int(anio) if anio.isdigit() else None
            if not marca or not sistema:
                self._json({"error": "faltan marca y sistema"}, 400)
                return
            import time
            import ficha as motor
            t0 = time.time()
            items = motor.construir(
                BOT, marca, anio, modelo, sistema,
                incluir_web=q.get("web", ["1"])[0] in ("1", "true", "si"),
                max_verificar=int(q.get("verificar", ["15"])[0] or 15),
            )
            if partes.path == "/api/ficha.xlsx":
                import tempfile
                from pathlib import Path as _P
                tmp = _P(tempfile.gettempdir()) / f"ficha_{marca}.xlsx".replace(" ", "_")
                motor.exportar(items, tmp, marca, anio, modelo, sistema)
                datos = tmp.read_bytes()
                nombre = f"Ficha_{marca}_{modelo or 'todos'}_{anio or 'todos'}_{sistema}.xlsx".replace(" ", "_")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)
                return
            self._json({
                "items": [i.fila() for i in items],
                "resumen": motor.resumen(items),
                "segundos": round(time.time() - t0, 1),
            })
            return

        if partes.path in ("/api/web", "/api/web.xlsx"):
            marca = q.get("marca", [""])[0]
            sistema = q.get("sistema", [""])[0]
            modelo = q.get("modelo", [""])[0] or None
            anio = q.get("anio", [""])[0]
            anio = int(anio) if anio.isdigit() else None
            if not marca or not sistema:
                self._json({"error": "faltan marca y sistema"}, 400)
                return
            import time
            import webpartes
            t0 = time.time()
            items = webpartes.buscar(
                marca, modelo, anio, sistema,
                paginas=int(q.get("paginas", ["4"])[0] or 4),
                motor=q.get("motor", ["google"])[0],
                perfil=q.get("perfil", ["auto"])[0],
                visible=q.get("visible", ["0"])[0] in ("1", "true", "si"),
            )
            if partes.path == "/api/web.xlsx":
                import tempfile
                from pathlib import Path as _P
                tmp = _P(tempfile.gettempdir()) / f"web_{marca}.xlsx".replace(" ", "_")
                webpartes.exportar(items, tmp, marca, modelo, anio, sistema)
                datos = tmp.read_bytes()
                nombre = f"Google_{marca}_{modelo or 'todos'}_{sistema}.xlsx".replace(" ", "_")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)
                return
            self._json({
                "items": [i.fila() for i in items],
                "segundos": round(time.time() - t0, 1),
            })
            return

        self._json({"error": "ruta no encontrada"}, 404)


class Servidor(ThreadingHTTPServer):
    # En Windows SO_REUSEADDR permite que dos procesos escuchen el mismo puerto
    # y las peticiones acaban en el proceso viejo. Se desactiva.
    allow_reuse_address = False
    daemon_threads = True


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    servidor = Servidor(("127.0.0.1", PUERTO), Handler)
    print(f"Bot de repuestos en http://localhost:{PUERTO}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
