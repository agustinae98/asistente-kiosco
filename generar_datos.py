"""
Genera un año de ventas de EJEMPLO para un kiosco, con el stock actual de cada producto,
y lo guarda en datos/kiosco.db (SQLite). Es la base que consulta el asistente.

Los datos son inventados, pero siguen patrones de un kiosco real:
- más ventas los viernes y sábados, y en los horarios de la mañana, el mediodía y la tarde-noche;
- bebidas y helados que se venden mucho más en verano;
- precios que suben todos los meses (inflación);
- cada vez más pagos con Mercado Pago y transferencia, y menos en efectivo.

Uso:  python generar_datos.py
"""
import math
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DB = RAIZ / "datos" / "kiosco.db"

random.seed(42)  # misma semilla = mismos datos cada vez que se corre

DIAS = 365
HASTA = date(2026, 12, 13)
DESDE = HASTA - timedelta(days=DIAS - 1)
INFLACION_MENSUAL = 0.022  # 2,2 % por mes

# nombre, categoría, unidad, costo inicial ($), margen (%), popularidad
PRODUCTOS = [
    ("Coca-Cola 500 ml", "Bebidas", "u", 950, 50, 10),
    ("Coca-Cola 1,5 L", "Bebidas", "u", 1900, 45, 5),
    ("Agua mineral 500 ml", "Bebidas", "u", 520, 60, 8),
    ("Agua saborizada 500 ml", "Bebidas", "u", 780, 55, 5),
    ("Gaseosa lima-limón 500 ml", "Bebidas", "u", 900, 50, 4),
    ("Cerveza lata 473 ml", "Bebidas", "u", 1250, 45, 6),
    ("Energizante 250 ml", "Bebidas", "u", 1300, 50, 3),
    ("Alfajor de chocolate", "Golosinas", "u", 480, 60, 10),
    ("Alfajor triple", "Golosinas", "u", 750, 55, 5),
    ("Chicles menta x10", "Golosinas", "u", 260, 70, 6),
    ("Caramelos masticables", "Golosinas", "u", 90, 80, 5),
    ("Chocolate con maní 100 g", "Golosinas", "u", 1400, 50, 3),
    ("Turrón de maní", "Golosinas", "u", 210, 70, 4),
    ("Papas fritas 150 g", "Snacks", "u", 1600, 45, 5),
    ("Maní salado 120 g", "Snacks", "u", 850, 50, 3),
    ("Palitos salados 100 g", "Snacks", "u", 700, 50, 3),
    ("Galletitas surtidas 300 g", "Almacén", "u", 1450, 40, 4),
    ("Galletitas de agua", "Almacén", "u", 900, 40, 4),
    ("Yerba mate 500 g", "Almacén", "u", 2300, 35, 5),
    ("Azúcar 1 kg", "Almacén", "u", 1100, 30, 3),
    ("Pan lactal", "Almacén", "u", 1900, 35, 4),
    ("Fideos 500 g", "Almacén", "u", 950, 35, 2),
    ("Leche entera 1 L", "Lácteos", "u", 1150, 35, 6),
    ("Yogur bebible 1 L", "Lácteos", "u", 1700, 35, 3),
    ("Manteca 200 g", "Lácteos", "u", 1800, 35, 2),
    ("Jamón cocido", "Fiambres", "kg", 9800, 45, 4),
    ("Queso de máquina", "Fiambres", "kg", 8600, 45, 4),
    ("Salame", "Fiambres", "kg", 12500, 45, 2),
    ("Helado palito agua", "Helados", "u", 450, 70, 4),
    ("Helado palito crema", "Helados", "u", 750, 65, 4),
    ("Pote de helado 1/4 kg", "Helados", "u", 2600, 50, 2),
    ("Encendedor", "Varios", "u", 700, 70, 3),
    ("Pilas AA x2", "Varios", "u", 1600, 60, 1),
    ("Lavandina 1 L", "Limpieza", "u", 800, 40, 2),
    ("Jabón en polvo 400 g", "Limpieza", "u", 1700, 35, 1),
]

# Peso de cada día de la semana (lunes = 0) y de cada hora
PESO_DIA = [0.95, 0.92, 0.95, 1.0, 1.2, 1.25, 0.78]
PESO_HORA = {7: 0.5, 8: 1.3, 9: 1.2, 10: 0.9, 11: 0.9, 12: 1.4, 13: 1.3, 14: 0.7, 15: 0.6,
             16: 0.8, 17: 1.1, 18: 1.4, 19: 1.6, 20: 1.5, 21: 1.1, 22: 0.6}
# Temporada (mes 1-12): más movimiento en verano y en las vacaciones de invierno
PESO_MES = {1: 1.15, 2: 1.1, 3: 1.0, 4: 0.95, 5: 0.92, 6: 0.9, 7: 1.0, 8: 0.92, 9: 0.95, 10: 1.0, 11: 1.05, 12: 1.15}
# Cuánto cambia cada categoría con el calor (verano = 1, invierno = 0)
EFECTO_CALOR = {"Bebidas": 0.8, "Helados": 3.0, "Golosinas": -0.1, "Lácteos": 0.0, "Almacén": 0.0,
                "Snacks": 0.2, "Fiambres": -0.1, "Varios": 0.0, "Limpieza": 0.0}
MEDIOS = ["Efectivo", "Débito", "Transferencia", "Mercado Pago"]


def calor(d):
    """1 en pleno verano (enero), 0 en pleno invierno (julio)."""
    return (math.cos((d.timetuple().tm_yday - 15) / 365 * 2 * math.pi) + 1) / 2


def probabilidades_medio(avance):
    """avance va de 0 (inicio del año) a 1 (hoy): los pagos digitales crecen."""
    return [0.50 - 0.14 * avance, 0.25 - 0.02 * avance, 0.10 + 0.04 * avance, 0.15 + 0.12 * avance]


def crear_tablas(con):
    con.executescript("""
        DROP TABLE IF EXISTS stock;
        DROP TABLE IF EXISTS venta_items;
        DROP TABLE IF EXISTS ventas;
        DROP TABLE IF EXISTS productos;
        CREATE TABLE productos (
            id        INTEGER PRIMARY KEY,
            nombre    TEXT NOT NULL,
            categoria TEXT NOT NULL,
            unidad    TEXT NOT NULL            -- 'u' = unidad, 'kg' = por peso
        );
        CREATE TABLE ventas (
            id     INTEGER PRIMARY KEY,
            fecha  TEXT NOT NULL,              -- 'AAAA-MM-DD HH:MM' (hora local)
            medio  TEXT NOT NULL,              -- Efectivo, Débito, Transferencia, Mercado Pago
            total  REAL NOT NULL
        );
        CREATE TABLE venta_items (
            venta_id    INTEGER NOT NULL REFERENCES ventas(id),
            producto_id INTEGER NOT NULL REFERENCES productos(id),
            cantidad    REAL NOT NULL,
            precio_unit REAL NOT NULL,         -- precio de venta en ese momento
            costo_unit  REAL NOT NULL,         -- costo en ese momento (para calcular la ganancia)
            subtotal    REAL NOT NULL
        );
        CREATE TABLE stock (
            producto_id INTEGER PRIMARY KEY REFERENCES productos(id),
            actual      REAL NOT NULL,         -- lo que hay hoy en el kiosco
            minimo      REAL NOT NULL,         -- por debajo de esto hay que reponer
            costo       REAL NOT NULL,         -- costo actual de compra
            precio      REAL NOT NULL,         -- precio de venta actual
            proveedor   TEXT NOT NULL
        );
        CREATE INDEX idx_ventas_fecha ON ventas(fecha);
        CREATE INDEX idx_items_venta ON venta_items(venta_id);
    """)


PROVEEDORES = {"Bebidas": "Distribuidora Norte", "Helados": "Helados Frío Sur", "Golosinas": "Golosinera Salta",
               "Snacks": "Golosinera Salta", "Lácteos": "Lácteos del Valle", "Fiambres": "Lácteos del Valle",
               "Almacén": "Mayorista Central", "Limpieza": "Mayorista Central", "Varios": "Mayorista Central"}


def cargar_stock(con):
    """Stock de hoy: el mínimo cubre unos 4 días de venta; algunos productos quedan por debajo."""
    hace_30 = (HASTA - timedelta(days=29)).isoformat()
    vendidos = dict(con.execute(
        "SELECT i.producto_id, SUM(i.cantidad) / 30.0 FROM venta_items i JOIN ventas v ON v.id = i.venta_id "
        "WHERE v.fecha >= ? GROUP BY i.producto_id", (hace_30,)).fetchall())
    ultimos = {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT producto_id, costo_unit, precio_unit FROM venta_items WHERE rowid IN "
        "(SELECT MAX(rowid) FROM venta_items GROUP BY producto_id)")}
    filas = []
    for i, p in enumerate(PRODUCTOS, start=1):
        por_dia = vendidos.get(i, 0.1)
        kg = p[2] == "kg"
        minimo = round(max(por_dia * 4, 0.5 if kg else 3), 1 if kg else 0)
        # 1 de cada 4 productos queda bajo el mínimo (hay que reponer)
        factor = random.uniform(0.1, 0.9) if random.random() < 0.25 else random.uniform(1.2, 4)
        actual = round(minimo * factor, 1 if kg else 0)
        costo, precio = ultimos.get(i, (p[3], p[3] * (1 + p[4] / 100)))
        filas.append((i, actual, minimo, costo, precio, PROVEEDORES[p[1]]))
    con.executemany("INSERT INTO stock VALUES (?, ?, ?, ?, ?, ?)", filas)


def main():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    crear_tablas(con)
    con.executemany("INSERT INTO productos (id, nombre, categoria, unidad) VALUES (?, ?, ?, ?)",
                    [(i + 1, p[0], p[1], p[2]) for i, p in enumerate(PRODUCTOS)])

    ventas, items = [], []
    venta_id = 0
    horas = list(PESO_HORA)
    for n in range(DIAS):
        d = DESDE + timedelta(days=n)
        avance = n / (DIAS - 1)
        meses = (d.year - DESDE.year) * 12 + d.month - DESDE.month
        aumento = (1 + INFLACION_MENSUAL) ** meses
        c = calor(d)
        pesos_prod = [p[5] * max(0.05, 1 + EFECTO_CALOR[p[1]] * (c - 0.5)) for p in PRODUCTOS]
        tickets = round(82 * PESO_DIA[d.weekday()] * PESO_MES[d.month] * random.uniform(0.85, 1.15))
        horas_del_dia = [h for h in horas if not (d.weekday() == 6 and h < 9)]  # domingo abre a las 9
        pesos_hora = [PESO_HORA[h] for h in horas_del_dia]
        for _ in range(tickets):
            venta_id += 1
            h = random.choices(horas_del_dia, pesos_hora)[0]
            fecha = datetime(d.year, d.month, d.day, h, random.randrange(60))
            cantidad_productos = random.choices([1, 2, 3, 4], [0.55, 0.28, 0.12, 0.05])[0]
            elegidos = set(random.choices(range(len(PRODUCTOS)), pesos_prod, k=cantidad_productos))
            total = 0
            for i in elegidos:
                nombre, cat, unidad, costo0, margen, _pop = PRODUCTOS[i]
                costo = round(costo0 * aumento, 2)
                precio = round(costo * (1 + margen / 100) / 10) * 10  # redondeado a $10
                if unidad == "kg":
                    cant = random.choice([0.1, 0.15, 0.2, 0.25, 0.3, 0.5])
                else:
                    cant = random.choices([1, 2, 3], [0.8, 0.15, 0.05])[0]
                subtotal = round(cant * precio, 2)
                total += subtotal
                items.append((venta_id, i + 1, cant, precio, costo, subtotal))
            medio = random.choices(MEDIOS, probabilidades_medio(avance))[0]
            ventas.append((venta_id, fecha.strftime("%Y-%m-%d %H:%M"), medio, round(total, 2)))

    con.executemany("INSERT INTO ventas VALUES (?, ?, ?, ?)", ventas)
    con.executemany("INSERT INTO venta_items VALUES (?, ?, ?, ?, ?, ?)", items)
    cargar_stock(con)
    con.commit()
    con.close()
    print(f"Listo: {len(ventas):,} ventas y {len(items):,} ítems entre {DESDE} y {HASTA} -> {DB}")


if __name__ == "__main__":
    main()
