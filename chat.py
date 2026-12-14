"""
Chat con el asistente del kiosco en la terminal.

Uso:  python chat.py
Escribí tu pregunta y apretá Enter. Para salir: "salir". Para empezar una charla nueva: "nueva".
"""
import os
import sys

from asistente.agente import Asistente, falta_configurar

CIAN, ROSA, GRIS, NEGRITA, FIN = "\033[96m", "\033[95m", "\033[90m", "\033[1m", "\033[0m"
NOMBRES = {
    "productos_para_reponer": "revisando el stock",
    "resumen_ventas": "sumando las ventas",
    "buscar_producto": "buscando el producto",
    "consultar_sql": "consultando la base de datos",
}


def mostrar_herramienta(nombre, datos):
    print(f"{GRIS}   🔧 {NOMBRES.get(nombre, nombre)}...{FIN}")
    if nombre == "consultar_sql":
        print(f"{GRIS}      {datos.get('consulta', '')}{FIN}")


def main():
    if sys.platform == "win32":
        os.system("")  # activa los colores en la terminal de Windows
        sys.stdout.reconfigure(encoding="utf-8")
    problema = falta_configurar()
    if problema:
        print(problema)
        return
    asistente = Asistente()
    print(f"{NEGRITA}{CIAN}🤖 Asistente del kiosco{FIN}  {GRIS}({asistente.proveedor} · {asistente.modelo}){FIN}")
    print(f"{GRIS}Escribí 'salir' para terminar o 'nueva' para empezar de cero.{FIN}")
    print(f"{GRIS}Probá: ¿qué me falta reponer? · ¿cuánto vendí esta semana? · ¿a qué hora vendo más cerveza?{FIN}\n")
    while True:
        try:
            pregunta = input(f"{ROSA}{NEGRITA}Vos ›{FIN} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not pregunta:
            continue
        if pregunta.lower() in ("salir", "chau", "exit"):
            break
        if pregunta.lower() == "nueva":
            asistente.reiniciar()
            print(f"{GRIS}Listo, empezamos una charla nueva.{FIN}\n")
            continue
        try:
            respuesta = asistente.preguntar(pregunta, mostrar_herramienta)
        except Exception as e:
            print(f"{ROSA}No pude conectarme con la IA: {e}{FIN}\n")
            asistente.reiniciar()
            continue
        print(f"\n{CIAN}{NEGRITA}Asistente ›{FIN} {respuesta}\n")
    print("¡Hasta luego! 👋")


if __name__ == "__main__":
    main()
