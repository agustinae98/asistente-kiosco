"""
Las HERRAMIENTAS del agente: funciones de Python que la IA puede pedir que se ejecuten.

La IA no toca la base de datos directamente. Lo que hace es:
  1. leer la descripción de cada herramienta (HERRAMIENTAS, más abajo),
  2. decidir cuál le sirve para responder y con qué datos,
  3. pedirnos que la ejecutemos; nosotros la corremos acá y le devolvemos el resultado.

Todas las herramientas abren la base en modo SOLO LECTURA: la IA puede consultar, nunca modificar.
"""
import json
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "datos" / "kiosco.db"
MAX_FILAS = 50


def asegurar_base():
    """Si la base de ejemplo no existe (por ejemplo, recién publicada en la nube), la crea."""
    if not DB.exists():
        import sys
        sys.path.insert(0, str(DB.parent.parent))
        import generar_datos
        generar_datos.main()


def conectar():
    asegurar_base()
    # mode=ro -> SQLite rechaza cualquier INSERT, UPDATE, DELETE o DROP
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def fecha_de_hoy():
    """Los datos son de ejemplo: 'hoy' es el último día con ventas en la base."""
    with conectar() as con:
        return con.execute("SELECT date(MAX(fecha)) FROM ventas").fetchone()[0]


def _filas(cursor):
    return [dict(f) for f in cursor.fetchall()]


# ---------------------------------------------------------------------------
# 1. Productos para reponer
# ---------------------------------------------------------------------------
def productos_para_reponer(dias_a_cubrir: int = 7):
    """Productos con stock por debajo del mínimo, cuánto pedir para cubrir N días y a quién."""
    hoy = date.fromisoformat(fecha_de_hoy())
    desde = (hoy - timedelta(days=29)).isoformat()
    with conectar() as con:
        filas = _filas(con.execute("""
            SELECT p.nombre, p.unidad, s.actual, s.minimo, s.proveedor, s.costo,
                   COALESCE((SELECT SUM(i.cantidad) FROM venta_items i JOIN ventas v ON v.id = i.venta_id
                             WHERE i.producto_id = p.id AND v.fecha >= :desde), 0) / 30.0 AS venta_por_dia
            FROM stock s JOIN productos p ON p.id = s.producto_id
            WHERE s.actual < s.minimo
            ORDER BY s.actual / s.minimo
        """, {"desde": desde}))
    for f in filas:
        por_dia = f["venta_por_dia"]
        f["venta_por_dia"] = round(por_dia, 1)
        f["dias_que_alcanza"] = round(f["actual"] / por_dia, 1) if por_dia else None
        pedir = max(por_dia * dias_a_cubrir + f["minimo"] - f["actual"], 0)
        f["cantidad_sugerida"] = round(pedir, 1) if f["unidad"] == "kg" else int(-(-pedir // 1))
        f["costo_estimado"] = round(f["cantidad_sugerida"] * f["costo"])
    return {"hoy": hoy.isoformat(), "dias_a_cubrir": dias_a_cubrir, "productos": filas,
            "costo_total_estimado": sum(f["costo_estimado"] for f in filas)}


# ---------------------------------------------------------------------------
# 2. Resumen de ventas de un período
# ---------------------------------------------------------------------------
def resumen_ventas(desde: str, hasta: str):
    """Totales de ventas entre dos fechas (AAAA-MM-DD, ambas incluidas)."""
    fin = (date.fromisoformat(hasta) + timedelta(days=1)).isoformat()
    p = {"desde": desde, "fin": fin}
    with conectar() as con:
        totales = dict(con.execute("""
            SELECT COUNT(*) AS tickets, ROUND(COALESCE(SUM(total), 0)) AS ventas,
                   ROUND(COALESCE(AVG(total), 0)) AS ticket_promedio
            FROM ventas WHERE fecha >= :desde AND fecha < :fin""", p).fetchone())
        totales["ganancia"] = con.execute("""
            SELECT ROUND(COALESCE(SUM(i.subtotal - i.cantidad * i.costo_unit), 0))
            FROM venta_items i JOIN ventas v ON v.id = i.venta_id
            WHERE v.fecha >= :desde AND v.fecha < :fin""", p).fetchone()[0]
        mas_vendidos = _filas(con.execute("""
            SELECT pr.nombre, ROUND(SUM(i.cantidad), 1) AS cantidad, ROUND(SUM(i.subtotal)) AS facturacion
            FROM venta_items i JOIN ventas v ON v.id = i.venta_id JOIN productos pr ON pr.id = i.producto_id
            WHERE v.fecha >= :desde AND v.fecha < :fin
            GROUP BY pr.id ORDER BY facturacion DESC LIMIT 5""", p))
        medios = _filas(con.execute("""
            SELECT medio, COUNT(*) AS tickets, ROUND(SUM(total)) AS monto
            FROM ventas WHERE fecha >= :desde AND fecha < :fin GROUP BY medio ORDER BY monto DESC""", p))
    return {"desde": desde, "hasta": hasta, **totales, "mas_vendidos": mas_vendidos, "medios_de_pago": medios}


# ---------------------------------------------------------------------------
# 3. Buscar un producto
# ---------------------------------------------------------------------------
def buscar_producto(texto: str):
    """Busca productos por parte del nombre y devuelve stock, precio, costo, proveedor y ventas recientes."""
    hoy = date.fromisoformat(fecha_de_hoy())
    desde = (hoy - timedelta(days=29)).isoformat()
    with conectar() as con:
        filas = _filas(con.execute("""
            SELECT p.nombre, p.categoria, p.unidad, s.actual AS stock, s.minimo, s.precio, s.costo, s.proveedor,
                   ROUND(COALESCE((SELECT SUM(i.cantidad) FROM venta_items i JOIN ventas v ON v.id = i.venta_id
                                   WHERE i.producto_id = p.id AND v.fecha >= :desde), 0), 1) AS vendido_30_dias
            FROM productos p JOIN stock s ON s.producto_id = p.id
            WHERE p.nombre LIKE :texto
            ORDER BY p.nombre LIMIT 10""", {"desde": desde, "texto": f"%{texto}%"}))
    return {"encontrados": len(filas), "productos": filas}


# ---------------------------------------------------------------------------
# 4. Consulta SQL libre (solo lectura) para preguntas que las otras no cubren
# ---------------------------------------------------------------------------
def consultar_sql(consulta: str):
    """Corre una consulta SELECT y devuelve como máximo 50 filas."""
    limpia = consulta.strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", limpia) or ";" in limpia:
        return {"error": "Solo se permite UNA consulta que empiece con SELECT o WITH."}
    try:
        with conectar() as con:
            cur = con.execute(limpia)
            columnas = [c[0] for c in cur.description]
            filas = cur.fetchmany(MAX_FILAS + 1)
    except sqlite3.Error as e:
        # Le devolvemos el error a la IA: así puede corregir la consulta y volver a intentar
        return {"error": f"Error de SQL: {e}"}
    return {"columnas": columnas, "filas": [list(f) for f in filas[:MAX_FILAS]],
            "recortado": len(filas) > MAX_FILAS}


# ---------------------------------------------------------------------------
# Descripción de las herramientas para la IA (formato de la API de Claude)
# ---------------------------------------------------------------------------
HERRAMIENTAS = [
    {
        "name": "productos_para_reponer",
        "description": "Lista los productos con stock por debajo del mínimo, cuántos días les alcanza, "
                       "cuánto conviene pedir, a qué proveedor y cuánto costaría. Usala para preguntas sobre "
                       "qué falta, qué reponer o qué pedir.",
        "input_schema": {
            "type": "object",
            "properties": {"dias_a_cubrir": {"type": "integer",
                                             "description": "Días de venta que tiene que cubrir el pedido. Por defecto 7."}},
        },
    },
    {
        "name": "resumen_ventas",
        "description": "Totales de un período: ventas, tickets, ticket promedio, ganancia bruta, los 5 productos "
                       "que más facturaron y los medios de pago. Fechas en formato AAAA-MM-DD, ambas incluidas.",
        "input_schema": {
            "type": "object",
            "properties": {"desde": {"type": "string", "description": "Primer día, AAAA-MM-DD"},
                           "hasta": {"type": "string", "description": "Último día, AAAA-MM-DD"}},
            "required": ["desde", "hasta"],
        },
    },
    {
        "name": "buscar_producto",
        "description": "Busca productos por parte del nombre (por ejemplo 'coca' o 'alfajor') y devuelve stock, "
                       "mínimo, precio, costo, proveedor y lo vendido en los últimos 30 días.",
        "input_schema": {
            "type": "object",
            "properties": {"texto": {"type": "string", "description": "Parte del nombre del producto"}},
            "required": ["texto"],
        },
    },
    {
        "name": "consultar_sql",
        "description": "Corre UNA consulta SQL de solo lectura (SELECT o WITH) sobre la base SQLite del kiosco y "
                       "devuelve hasta 50 filas. Usala solo si las otras herramientas no alcanzan.",
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string", "description": "Consulta SQL para SQLite"}},
            "required": ["consulta"],
        },
    },
]

FUNCIONES = {
    "productos_para_reponer": productos_para_reponer,
    "resumen_ventas": resumen_ventas,
    "buscar_producto": buscar_producto,
    "consultar_sql": consultar_sql,
}


def ejecutar(nombre: str, datos: dict) -> str:
    """Corre la herramienta que pidió la IA y devuelve el resultado como texto JSON."""
    if nombre not in FUNCIONES:
        return json.dumps({"error": f"No existe la herramienta {nombre}"})
    try:
        resultado = FUNCIONES[nombre](**datos)
    except Exception as e:  # cualquier problema vuelve a la IA como mensaje, no rompe el programa
        resultado = {"error": f"{type(e).__name__}: {e}"}
    return json.dumps(resultado, ensure_ascii=False, default=str)
