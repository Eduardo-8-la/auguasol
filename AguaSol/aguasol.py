"""AguaSol: Python calcula y genera el HTML. La pagina no usa JavaScript."""
import json, math, sqlite3, webbrowser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qsl, urlencode, urlsplit

import basedatos as bd
import catalogo

CULTIVOS = {}  # se carga desde la base de datos
RAD = {"6": "Despejado", "4.5": "Parcial", "2.5": "Nublado"}          # horas de sol pico
CAMPOS = [("area", "Área (ha)", 2), ("ref", "Agua del cultivo (m³/ha al día)", 50),
          ("H", "Altura de elevación (m)", 30), ("L", "Longitud de tubería (m)", 50),
          ("bomba", "Potencia de la bomba (kW)", 3), ("ef", "Eficiencia bomba y motor (%)", 45),
          ("n", "Cantidad de paneles", 6), ("wp", "Potencia de cada panel (W)", 550),
          ("tanque", "Capacidad del tanque (m³)", 40), ("precio", "Precio del diésel (S/ por litro)", 4.5),
          ("consumo", "Consumo diésel (L/kWh)", 0.35)]
VARS = {"H": "Altura", "tanque": "Tanque", "n": "Paneles", "bomba": "Bomba"}
TABS = ["Animación", "Gráfico", "Escenarios", "Costos", "Tabla", "Cómo se calcula"]


def cargar_cultivos():
    CULTIVOS.clear()
    CULTIVOS.update(bd.sql("SELECT nombre, agua FROM cultivos ORDER BY rowid"))


def limpiar(q):
    cargar_cultivos()
    d = {"cultivo": q.get("cultivo") if q.get("cultivo") in CULTIVOS else next(iter(CULTIVOS), "Sin cultivo"),
         "rad": q.get("rad") if q.get("rad") in RAD else "6",
         "var": q.get("var") if q.get("var") in VARS else "H",
         "tab": q.get("tab") if q.get("tab") in [str(i) for i in range(6)] else "0"}
    for k, _, v in CAMPOS:
        try:
            x = float(str(q.get(k, v)).replace(",", "."))
            d[k] = x if math.isfinite(x) and 0 <= x <= 1e6 else v
        except ValueError:
            d[k] = v
    d["ef"] = min(d["ef"], 100)
    if q.get("antes") in CULTIVOS and q["antes"] != d["cultivo"]:
        d["ref"] = CULTIVOS[d["cultivo"]]
    return d


def simular(d, psh):
    dem = d["area"] * d["ref"]
    kwhm3 = 1000 * 9.81 * d["H"] / (d["ef"] / 100) / 3.6e6
    forma = [math.sin(math.pi * (h - 5.5) / 12) if 6 <= h < 18 else 0 for h in range(24)]
    pot = [d["n"] * d["wp"] / 1000 * s * psh / sum(forma) for s in forma]
    agua = [min(p, d["bomba"]) / kwhm3 for p in pot]
    nivel = 0
    for _ in range(30):
        filas, uso, deficit, sobra = [], 0, 0, 0
        for h, q in enumerate(agua):
            pide = dem / 12 if 6 <= h < 18 else 0
            hay = nivel + q
            da = min(hay, pide)
            ex = max(0, hay - da - d["tanque"])
            nivel = hay - da - ex
            uso, deficit, sobra = uso + da, deficit + pide - da, sobra + ex
            filas.append((q, nivel, pide - da))
    return dict(dem=dem, kwhm3=kwhm3, pot=pot, agua=agua, filas=filas, uso=uso,
                deficit=deficit, sobra=sobra, cob=min(100, uso / dem * 100))


def linea(puntos, color, extra=""):
    p = " ".join(f"{x:.1f},{y:.1f}" for x, y in puntos)
    return f'<polyline points="{p}" style="fill:none;stroke:var(--{color});stroke-width:3" {extra}/>'


def anim(attr, valores):
    v = ";".join(f"{x:.2f}" for x in valores)
    return f'<animate attributeName="{attr}" values="{v}" dur="18s" calcMode="discrete" repeatCount="indefinite"/>'


def escena(d, r):
    horas = range(24)
    alto = [f[1] / d["tanque"] * 80 if d["tanque"] else 0 for f in r["filas"]]
    sx = [70 - 55 * math.cos(math.pi * (h - 5.5) / 12) for h in horas]
    sy = [80 - 60 * math.sin(math.pi * (h - 5.5) / 12) if 6 <= h < 18 else -500 for h in horas]
    s = f'<circle r="14" style="fill:var(--sol)">{anim("cx", sx)}{anim("cy", sy)}</circle>'
    s += '<path d="M40 140L60 100H120L100 140Z"/><circle cx="205" cy="135" r="24"/>'
    activos = [[p > 0 for p in r["pot"]], [f[0] > 0 for f in r["filas"]],
               [6 <= h < 18 and r["filas"][h][2] < r["dem"] / 12 - .01 for h in horas]]
    for (x1, x2), on in zip([(112, 180), (230, 330), (412, 470)], activos):
        s += (f'<line x1="{x1}" x2="{x2}" y1="135" y2="135" style="stroke:var(--agua);stroke-width:6;stroke-dasharray:10 6">'
              f'<animate attributeName="stroke-dashoffset" from="32" to="0" dur=".8s" repeatCount="indefinite"/>'
              f'{anim("opacity", [1 if a else .15 for a in on])}</line>')
    s += f'<rect x="330" width="80">{anim("y", [150 - a for a in alto])}{anim("height", alto)}</rect>'
    s += '<rect x="330" y="70" width="80" height="80" style="fill:none;stroke:var(--ink);stroke-width:3"/>'
    for i in range(4):
        s += f'<path d="M{490+i*25} 150v-30m0 12l-9-10m9 4l9-10" style="stroke:var(--agua);stroke-width:4;fill:none"/>'
    for x, t in [(60, "Paneles"), (185, "Bomba"), (350, "Tanque"), (510, "Cultivo")]:
        s += f'<text x="{x}" y="166">{t}</text>'
    for h in horas:
        s += (f'<text x="520" y="20" opacity="0">Hora {h}:00'
              f'{anim("opacity", [1 if i == h else 0 for i in horas])}</text>')
    return f'<svg viewBox="0 0 600 170">{s}</svg>'


def grafico(d, r):
    mp, mq, mt = max(r["pot"]) or 1, max(r["agua"]) or 1, d["tanque"] or 1
    y = lambda v, m: 190 - v / m * 170
    barras = "".join(f'<rect x="{h*25+4}" y="{y(q, mq):.1f}" width="17" height="{190-y(q, mq):.1f}">'
                     f'<title>{h}:00: {r["pot"][h]:.2f} kW, {q:.1f} m³, tanque {n:.1f} m³</title></rect>'
                     for h, (q, n, _) in enumerate(r["filas"]))
    s = f'<g class="s-agua" style="opacity:.75">{barras}</g>'
    s += f'<g class="s-pot">{linea([(h*25+12, y(p, mp)) for h, p in enumerate(r["pot"])], "sol")}</g>'
    s += f'<g class="s-niv">{linea([(h*25+12, y(f[1], mt)) for h, f in enumerate(r["filas"])], "ink")}</g>'
    s += "".join(f'<text x="{h*25+4}" y="208">{h}h</text>' for h in range(0, 24, 3))
    return f'<svg viewBox="0 0 600 220">{s}</svg>'


def escenarios(d, r):
    k = d["var"]
    maximo = (d[k] or {"H": 30, "tanque": 40, "n": 6, "bomba": 3}[k]) * 2
    vals = [maximo * i / 20 for i in range(21)]
    if k == "H":
        vals = [max(1, v) for v in vals]
    if k == "n":
        vals = [round(v) for v in vals]
    x, y = lambda v: 40 + v / maximo * 540, lambda c: 170 - c * 1.5
    s = "".join(f'<line x1="40" x2="580" y1="{y(c)}" y2="{y(c)}" style="stroke:var(--line)"/><text x="4" y="{y(c)+4}">{c}%</text>'
                for c in (0, 50, 100))
    for psh, guion in [(6, ""), (4.5, "9 6"), (2.5, "2 5")]:
        s += linea([(x(v), y(simular({**d, k: v}, psh)["cob"])) for v in vals], "agua", f'stroke-dasharray="{guion}"')
    for v in vals:  # tocar un punto aplica ese valor
        nuevo = escape("/?" + urlencode({**d, k: round(v, 2), "antes": d["cultivo"], "tab": "2"}))
        s += (f'<a href="{nuevo}"><circle cx="{x(v):.1f}" cy="{y(simular({**d, k: v}, float(d["rad"]))["cob"]):.1f}" r="6" '
              f'style="fill:var(--sol)"><title>{v:.1f}</title></circle></a>')
    s += "".join(f'<text x="{x(maximo*t)-10:.0f}" y="190">{maximo*t:.1f}</text>' for t in (0, .5, 1))
    return f'<svg viewBox="0 0 600 200">{s}</svg>'


BASE = Path(__file__).parent


def leer(nombre):
    return (BASE / nombre).read_text(encoding="utf-8")


def pagina(d, aviso=""):
    def opciones(valores, elegido):
        return "".join(f'<option value="{escape(k)}"{" selected" if k == elegido else ""}>{escape(t)}</option>' for k, t in valores.items())
    lado = f'<label>Tipo de cultivo<select name="cultivo">{opciones({c: c for c in CULTIVOS}, d["cultivo"])}</select></label>'
    lado += f'<input type="hidden" name="antes" value="{escape(d["cultivo"])}">'
    lado += "".join(f'<label>{t}<input type="number" step="any" min="0" name="{k}" value="{d[k]:g}"></label>' for k, t, _ in CAMPOS)
    lado += f'<label>Radiación<select name="rad">{opciones(RAD, d["rad"])}</select></label>'
    lado += ('<button>Calcular</button><button formaction="/guardar">Guardar diseño</button>'
             f'<a class="btn" href="/exportar?{escape(urlencode(d))}">Exportar JSON</a><span>{aviso}</span>')
    tabs = "".join(f'<input type="radio" name="tab" id="t{i}" value="{i}"{" checked" if d["tab"] == str(i) else ""}>' for i in range(6))
    tabs += '<div class="tabs">' + "".join(f'<label for="t{i}">{t}</label>' for i, t in enumerate(TABS)) + "</div>"

    if not (d["area"] * d["ref"] and d["H"] and d["ef"]):
        der = '<div class="res">Completa área, agua del cultivo, altura y eficiencia con valores mayores que cero.</div>'
    else:
        r = simular(d, float(d["rad"]))
        estado = "alcanza para regar la parcela." if r["cob"] > 99.5 else "no alcanza."
        der = f'<div class="res"><b>{r["cob"]:.0f} %</b>de la demanda cubierta: el agua {estado}</div>'
        kpis = [("Demanda diaria", f'{r["dem"]:.1f} m³'), ("Agua bombeada", f'{sum(r["agua"]):.1f} m³'),
                ("Potencia que pide la bomba (6 h)", f'{r["dem"]/6*r["kwhm3"]:.2f} kW'), ("Potencia de paneles", f'{d["n"]*d["wp"]/1000:.2f} kW'),
                ("Déficit", f'{r["deficit"]:.1f} m³'), ("Sobrante", f'{r["sobra"]:.1f} m³')]
        der += '<div class="kpis">' + "".join(f"<div><b>{v}</b>{t}</div>" for t, v in kpis) + "</div>" + tabs
        costo = lambda v: v * r["kwhm3"] * d["consumo"] * d["precio"] * 30
        ley = "".join(f'<label><input type="checkbox" id="c-{k}" checked> {t}</label> ' for k, t in
                      [("pot", "Potencia (amarillo)"), ("agua", "Agua (barras)"), ("niv", "Tanque (línea oscura)")])
        tablas = "".join("<table><tr><th>Hora</th><th>Agua</th><th>Tanque</th><th>Déficit</th></tr>" + "".join(
            f"<tr><td>{h}:00</td>" + "".join(f"<td>{v:.1f}</td>" for v in r["filas"][h]) + "</tr>"
            for h in range(i, i + 12)) + "</table>" for i in (0, 12))
        paneles = [
            escena(d, r),
            f"<div>{ley}</div>{grafico(d, r)}<small>Cada serie usa su propia escala. Pasa el cursor por una barra.</small>",
            f'<div>Qué cambiar <select name="var">{opciones(VARS, d["var"])}</select> <button>Ver</button></div>{escenarios(d, r)}'
            "<small>Despejado: línea continua. Parcial: guiones. Nublado: puntos. Toca un punto amarillo para aplicar ese valor.</small>",
            f'<p>Regar toda la demanda con diésel: <b>S/ {costo(r["dem"]):.0f}</b> al mes</p>'
            f'<p>Con sol, completando el déficit con diésel: <b>S/ {costo(r["deficit"]):.0f}</b></p>'
            f'<p>Ahorro mensual (sin contar equipos): <b>S/ {costo(r["uso"]):.0f}</b></p>',
            f'<div class="dos">{tablas}</div>',
            "<p>P = ρ·g·Q·H / η. Sol repartido entre las 6:00 y las 18:00; el riego, en partes iguales en ese horario. Mes de 30 días.</p>"
            "<p>No incluye clima en tiempo real, sombras, desgaste, pérdidas por fricción (la longitud de tubería no cambia el resultado) "
            "ni variaciones del pozo. Son estimaciones: no reemplazan un estudio técnico ni una prueba de bombeo.</p>"]
        der += "".join(f'<section class="pan p{i}">{p}</section>' for i, p in enumerate(paneles))
    return Template(leer("plantilla.html")).substitute(estilo=leer("estilo.css"), datos=lado, resultados=der)


class Servidor(BaseHTTPRequestHandler):
    def enviar(self, cuerpo, tipo="text/html; charset=utf-8", extra={}):
        datos = cuerpo.encode("utf-8")
        self.send_response(200)
        for k, v in {"Content-Type": tipo, "Content-Length": str(len(datos)), **extra}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def ir(self, ruta):
        self.send_response(303)
        self.send_header("Location", ruta)
        self.end_headers()

    def do_GET(self):
        url = urlsplit(self.path)
        q = dict(parse_qsl(url.query))
        if url.path == "/catalogo":
            return self.enviar(catalogo.pagina(q.get("buscar", "")))
        if url.path == "/abrir":
            fila = bd.sql("SELECT datos FROM disenos WHERE id=?", (q.get("id"),))
            return self.ir("/?" + urlencode(json.loads(fila[0][0])) if fila else "/catalogo")
        if url.path == "/usar":
            fila = bd.sql("SELECT tipo, capacidad FROM productos WHERE id=?", (q.get("id"),))
            if not fila:
                return self.ir("/catalogo")
            tipo, capacidad = fila[0]
            d = limpiar(bd.ultimo_diseno())
            d[{"bomba": "bomba", "panel": "wp", "tanque": "tanque"}[tipo]] = capacidad
            return self.ir("/?" + urlencode(d))
        if url.path == "/exportar":
            return self.enviar(json.dumps(limpiar(q), ensure_ascii=False, indent=2), "application/json",
                               {"Content-Disposition": "attachment; filename=aguasol.json"})
        nombre = q.get("nombre", "").strip() or "Mi diseño"
        d = limpiar(q or bd.ultimo_diseno())
        aviso = ""
        if url.path == "/guardar":
            bd.guardar_diseno(nombre, d)
            aviso = "Diseño guardado."
        self.enviar(pagina(d, aviso))

    def do_POST(self):
        largo = int(self.headers.get("Content-Length", 0))
        q = dict(parse_qsl(self.rfile.read(largo).decode("utf-8")))
        aviso = "Hecho."
        try:
            if self.path == "/producto":
                bd.agregar_producto(q.get("tipo"), q.get("marca", ""), q.get("modelo", ""),
                                    q.get("capacidad", ""), q.get("precio", ""))
            elif self.path == "/cultivo":
                bd.sql("INSERT OR REPLACE INTO cultivos VALUES(?,?,?)",
                       (q["nombre"].strip(), bd.numero(q["agua"]), q.get("fuente", "")))
            elif self.path == "/borrar" and q.get("tabla") in ("productos", "disenos", "cultivos"):
                columna = "nombre" if q["tabla"] == "cultivos" else "id"
                bd.sql(f"DELETE FROM {q['tabla']} WHERE {columna}=?", (q.get("clave"),))
        except (KeyError, ValueError, sqlite3.Error) as error:
            aviso = f"No se pudo: {error}"
        self.enviar(catalogo.pagina(aviso=aviso))

    def log_message(self, *args):  # sin mensajes por cada visita
        pass


if __name__ == "__main__":
    bd.crear()
    servidor = ThreadingHTTPServer(("127.0.0.1", 8010), Servidor)
    direccion = f"http://127.0.0.1:{servidor.server_port}/"
    print("AguaSol abierto en", direccion)
    print("Deja esta ventana abierta. Para salir, ciérrala.")
    webbrowser.open(direccion)
    servidor.serve_forever()
