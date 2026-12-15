"""Base de datos de AguaSol (SQLite).
Carga masiva desde la terminal:  py basedatos.py productos.csv
Columnas del CSV: tipo,marca,modelo,capacidad,precio
(tipo: bomba en kW, panel en W, tanque en m3)"""
import csv, json, sqlite3, sys
from contextlib import closing
from pathlib import Path

ARCHIVO = Path(__file__).with_name("aguasol.db")
TIPOS = {"bomba": "kW", "panel": "W", "tanque": "m³"}


def sql(consulta, datos=()):
    with closing(sqlite3.connect(ARCHIVO)) as con, con:
        return con.execute(consulta, datos).fetchall()


def crear():
    sql("""CREATE TABLE IF NOT EXISTS disenos(id INTEGER PRIMARY KEY, nombre TEXT UNIQUE,
           datos TEXT, fecha REAL)""")
    sql("""CREATE TABLE IF NOT EXISTS productos(id INTEGER PRIMARY KEY, tipo TEXT, marca TEXT,
           modelo TEXT, capacidad REAL, precio REAL, UNIQUE(tipo, marca, modelo))""")
    sql("CREATE TABLE IF NOT EXISTS cultivos(nombre TEXT PRIMARY KEY, agua REAL, fuente TEXT)")
    if not sql("SELECT 1 FROM cultivos"):
        for fila in [("Maíz", 50, "Ejemplo del informe"), ("Arroz", 100, "Supuesto, verificar"),
                     ("Papa", 45, "Supuesto, verificar"), ("Hortalizas", 40, "Supuesto, verificar")]:
            sql("INSERT INTO cultivos VALUES(?,?,?)", fila)


def numero(texto):
    x = float(str(texto).strip().replace(",", "."))
    if not 0 <= x <= 1e6:
        raise ValueError("número fuera de rango")
    return x


def agregar_producto(tipo, marca, modelo, capacidad, precio):
    if tipo not in TIPOS or not modelo.strip():
        raise ValueError("tipo o modelo no válido")
    sql("""INSERT INTO productos(tipo,marca,modelo,capacidad,precio) VALUES(?,?,?,?,?)
           ON CONFLICT(tipo,marca,modelo) DO UPDATE SET capacidad=excluded.capacidad, precio=excluded.precio""",
        (tipo, marca.strip(), modelo.strip(), numero(capacidad), numero(precio or 0)))


def guardar_diseno(nombre, d):
    sql("""INSERT INTO disenos(nombre,datos,fecha) VALUES(?,?,julianday('now'))
           ON CONFLICT(nombre) DO UPDATE SET datos=excluded.datos, fecha=excluded.fecha""",
        (nombre, json.dumps(d, ensure_ascii=False)))


def ultimo_diseno():
    fila = sql("SELECT datos FROM disenos ORDER BY fecha DESC LIMIT 1")
    return json.loads(fila[0][0]) if fila else {}


def importar(ruta):
    bien = 0
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        primera = f.readline()
        f.seek(0)
        lector = csv.DictReader(f, delimiter=";" if ";" in primera else ",")
        for n, fila in enumerate(lector, start=2):
            try:
                agregar_producto(fila["tipo"].strip().lower(), fila["marca"], fila["modelo"],
                                 fila["capacidad"], fila["precio"])
                bien += 1
            except (KeyError, ValueError, AttributeError) as error:
                print(f"Fila {n} no importada: {error}")
    print(f"{bien} productos cargados.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    crear()
    importar(sys.argv[1])
