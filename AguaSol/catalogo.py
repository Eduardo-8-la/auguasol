"""Página del catálogo, generada en Python y sin JavaScript."""
from html import escape
import basedatos as bd

ESTILO = """body{font:15px sans-serif;margin:20px;background:#eef5f6;color:#10333d}
table{border-collapse:collapse;background:#fff;margin:8px 0 24px}td,th{border:1px solid #cfe0e3;padding:4px 10px}
form{display:inline}input,select,button{font:inherit;padding:3px}"""


def borrar(tabla, clave):
    return (f'<form method="post" action="/borrar"><input type="hidden" name="tabla" value="{tabla}">'
            f'<input type="hidden" name="clave" value="{escape(str(clave))}"><button>Borrar</button></form>')


def tabla(titulos, filas):
    cab = "".join(f"<th>{t}</th>" for t in titulos)
    cuerpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas)
    return f"<table><tr>{cab}</tr>{cuerpo}</table>"


def pagina(buscar="", aviso=""):
    patron = f"%{buscar}%"
    productos = bd.sql("""SELECT id,tipo,marca,modelo,capacidad,precio FROM productos
        WHERE tipo||' '||marca||' '||modelo LIKE ? ORDER BY tipo,capacidad LIMIT 200""", (patron,))
    total = bd.sql("SELECT COUNT(*) FROM productos")[0][0]
    opciones = "".join(f"<option>{t}</option>" for t in bd.TIPOS)
    return (f'<!doctype html><html lang="es"><meta charset="utf-8"><title>Catálogo</title><style>{ESTILO}</style>'
        f'<a href="/">Volver al simulador</a><h1>Catálogo</h1><p><b>{escape(aviso)}</b></p>'
        f'<h2>Productos ({total})</h2><form action="/catalogo"><input name="buscar" value="{escape(buscar)}">'
        '<button>Buscar</button></form><p>Agregar: <form method="post" action="/producto">'
        f'<select name="tipo">{opciones}</select> <input name="marca" placeholder="Marca"> '
        '<input name="modelo" placeholder="Modelo" required> <input name="capacidad" placeholder="Capacidad (kW, W o m³)" required> '
        '<input name="precio" placeholder="Precio S/"><button>Agregar</button></form></p>'
        + tabla(["Tipo", "Marca", "Modelo", "Capacidad", "Precio S/", "", ""],
                [[t, escape(m), escape(mo), f"{c:g} {bd.TIPOS[t]}", f"{p:.2f}",
                  f'<a href="/usar?id={i}">Usar</a>', borrar("productos", i)] for i, t, m, mo, c, p in productos])
        + "<h2>Diseños guardados</h2>"
        + tabla(["Nombre", "", ""], [[escape(n), f'<a href="/abrir?id={i}">Abrir</a>', borrar("disenos", i)]
                for i, n in bd.sql("SELECT id,nombre FROM disenos ORDER BY fecha DESC")])
        + '<h2>Cultivos</h2><form method="post" action="/cultivo"><input name="nombre" placeholder="Nombre" required> '
        '<input name="agua" placeholder="m³/ha al día" required> <input name="fuente" placeholder="Fuente del dato">'
        '<button>Agregar</button></form>'
        + tabla(["Cultivo", "m³/ha al día", "Fuente", ""], [[escape(n), f"{a:g}", escape(f or ""), borrar("cultivos", n)]
                for n, a, f in bd.sql("SELECT nombre,agua,fuente FROM cultivos ORDER BY nombre")]))
