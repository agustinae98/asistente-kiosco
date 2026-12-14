"""
El AGENTE: conversa con un modelo de IA y le da acceso a las herramientas del kiosco.

Cómo funciona el "bucle del agente" (lo más importante de este proyecto):

    1. Le mandamos a la IA la pregunta + la lista de herramientas.
    2. La IA responde de una de dos formas:
         a) con texto  -> es la respuesta final, la mostramos y listo;
         b) pidiendo usar una herramienta -> la ejecutamos en Python
            y le devolvemos el resultado.
    3. Volvemos al paso 2 hasta que la IA conteste con texto.

Así la IA puede encadenar varios pasos: por ejemplo, buscar un producto, después
consultar sus ventas y recién ahí responder.

Funciona con dos proveedores de IA (se elige con KIOSCO_PROVEEDOR en el archivo .env):
  - "groq"   (por defecto) GRATIS, sin tarjeta. Modelos abiertos con una API compatible con OpenAI.
  - "claude" la API de Anthropic (paga). Misma lógica, otro formato de mensajes.
"""
import json
import os
from datetime import date
from pathlib import Path

from . import herramientas


def cargar_env():
    """Lee el archivo .env (si existe) y carga sus variables, por ejemplo GROQ_API_KEY=..."""
    archivo = Path(__file__).resolve().parent.parent / ".env"
    if archivo.exists():
        # utf-8-sig: tolera archivos guardados con BOM (como los que crea PowerShell en Windows)
        for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
            if "=" in linea and not linea.strip().startswith("#"):
                clave, valor = linea.split("=", 1)
                os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


cargar_env()

PROVEEDORES = {
    "groq": {"clave": "GROQ_API_KEY", "modelo": "openai/gpt-oss-120b", "url": "https://api.groq.com/openai/v1"},
    "claude": {"clave": "ANTHROPIC_API_KEY", "modelo": "claude-haiku-5-5"},
}
MAX_PASOS = 8  # tope de vueltas por pregunta, para que nunca quede en un bucle infinito

ESQUEMA = """
Tablas de la base SQLite (fechas en texto 'AAAA-MM-DD HH:MM', hora local de Salta):
- productos(id, nombre, categoria, unidad)          unidad: 'u' = unidad, 'kg' = por peso
- ventas(id, fecha, medio, total)                   medio: Efectivo, Débito, Transferencia, Mercado Pago
- venta_items(venta_id, producto_id, cantidad, precio_unit, costo_unit, subtotal)
- stock(producto_id, actual, minimo, costo, precio, proveedor)
Ganancia de un ítem = subtotal - cantidad * costo_unit.
"""


def proveedor_elegido():
    return os.environ.get("KIOSCO_PROVEEDOR", "groq").lower()


def clave_necesaria():
    """Nombre de la variable con la clave que hace falta, o None si ya está cargada."""
    clave = PROVEEDORES.get(proveedor_elegido(), PROVEEDORES["groq"])["clave"]
    return None if os.environ.get(clave) else clave


def falta_configurar():
    """Devuelve un mensaje explicando qué falta configurar, o None si está todo listo."""
    if proveedor_elegido() not in PROVEEDORES:
        return f"KIOSCO_PROVEEDOR='{proveedor_elegido()}' no existe. Usá 'groq' (gratis) o 'claude'."
    falta = clave_necesaria()
    if falta:
        return (f"Falta la clave de la IA. Creá un archivo .env con la línea {falta}=tu-clave "
                "(mirá el README: con Groq es gratis y no pide tarjeta).")
    return None


def instrucciones():
    hoy = herramientas.fecha_de_hoy()
    dia = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][date.fromisoformat(hoy).weekday()]
    return f"""Sos el asistente del kiosco: ayudás a la dueña a entender sus ventas y su stock.
Hoy es {dia} {hoy}. Usá esa fecha para entender "hoy", "ayer", "esta semana", "el mes pasado", etc.

Reglas:
- Respondé en español rioplatense (vos), claro y breve, como hablándole a la dueña del negocio.
- Nunca inventes números: todo dato tiene que salir de una herramienta.
- Preferí las herramientas específicas; usá consultar_sql solo si no alcanzan.
- Escribí la plata como $12.345 (punto para los miles, sin decimales).
- Si ves algo útil para el negocio (un producto que se agota, una caída de ventas), mencionalo en una línea.
- Si te preguntan algo que no tiene que ver con el kiosco, decilo amablemente y ofrecé ayuda con el negocio.
{ESQUEMA}"""


class Asistente:
    """Usa el proveedor configurado. Siempre se usa igual: preguntar(texto) -> respuesta."""

    def __init__(self, cliente=None, proveedor=None, modelo=None):
        self.proveedor = (proveedor or proveedor_elegido()).lower()
        if self.proveedor not in PROVEEDORES:
            raise ValueError(f"Proveedor desconocido: {self.proveedor}. Usá 'groq' o 'claude'.")
        datos = PROVEEDORES[self.proveedor]
        self.modelo = modelo or os.environ.get("KIOSCO_MODELO") or datos["modelo"]
        if cliente is not None:
            self.cliente = cliente
        elif self.proveedor == "claude":
            import anthropic
            self.cliente = anthropic.Anthropic(api_key=os.environ.get(datos["clave"]))
        else:
            from openai import OpenAI
            self.cliente = OpenAI(api_key=os.environ.get(datos["clave"]), base_url=datos["url"])
        self.historial = []  # la conversación entera, para que recuerde lo que se habló

    def reiniciar(self):
        self.historial = []

    def preguntar(self, texto, al_usar_herramienta=None):
        """Recibe una pregunta y devuelve la respuesta final en texto.

        al_usar_herramienta(nombre, datos) es opcional: se llama cada vez que la IA usa una herramienta,
        así la interfaz puede mostrar "consultando..." mientras trabaja.
        """
        if self.proveedor == "claude":
            return self._preguntar_claude(texto, al_usar_herramienta)
        return self._preguntar_openai(texto, al_usar_herramienta)

    def _demasiados_pasos(self, rol_asistente="assistant"):
        aviso = "Uy, esta pregunta me llevó demasiados pasos. ¿Me la hacés de otra forma, más concreta?"
        self.historial.append({"role": rol_asistente, "content": aviso})  # la charla queda en orden para seguir
        return aviso

    # ------------------------------------------------------------------
    # Formato OpenAI (lo usan Groq y muchos otros proveedores)
    # ------------------------------------------------------------------
    def _preguntar_openai(self, texto, al_usar_herramienta):
        herramientas_openai = [
            {"type": "function",
             "function": {"name": h["name"], "description": h["description"], "parameters": h["input_schema"]}}
            for h in herramientas.HERRAMIENTAS
        ]
        self.historial.append({"role": "user", "content": texto})
        for _ in range(MAX_PASOS):
            respuesta = self.cliente.chat.completions.create(
                model=self.modelo,
                messages=[{"role": "system", "content": instrucciones()}] + self.historial,
                tools=herramientas_openai,
            )
            mensaje = respuesta.choices[0].message
            pedidos = mensaje.tool_calls or []
            # Guardamos lo que respondió la IA (texto y/o pedidos de herramientas)
            self.historial.append({
                "role": "assistant",
                "content": mensaje.content or "",
                **({"tool_calls": [{"id": p.id, "type": "function",
                                    "function": {"name": p.function.name, "arguments": p.function.arguments}}
                                   for p in pedidos]} if pedidos else {}),
            })
            if not pedidos:
                return (mensaje.content or "").strip()

            # La IA pidió una o más herramientas: las ejecutamos y le devolvemos los resultados
            for p in pedidos:
                try:
                    datos = json.loads(p.function.arguments or "{}")
                except json.JSONDecodeError:
                    datos = {}
                if al_usar_herramienta:
                    al_usar_herramienta(p.function.name, datos)
                self.historial.append({"role": "tool", "tool_call_id": p.id,
                                       "content": herramientas.ejecutar(p.function.name, datos)})
        return self._demasiados_pasos()

    # ------------------------------------------------------------------
    # Formato de la API de Claude (Anthropic)
    # ------------------------------------------------------------------
    def _preguntar_claude(self, texto, al_usar_herramienta):
        self.historial.append({"role": "user", "content": texto})
        for _ in range(MAX_PASOS):
            respuesta = self.cliente.messages.create(
                model=self.modelo,
                max_tokens=2048,
                system=instrucciones(),
                tools=herramientas.HERRAMIENTAS,
                messages=self.historial,
            )
            self.historial.append({"role": "assistant", "content": respuesta.content})
            if respuesta.stop_reason != "tool_use":
                return "".join(b.text for b in respuesta.content if b.type == "text").strip()

            resultados = []
            for bloque in respuesta.content:
                if bloque.type == "tool_use":
                    if al_usar_herramienta:
                        al_usar_herramienta(bloque.name, bloque.input)
                    resultados.append({"type": "tool_result", "tool_use_id": bloque.id,
                                       "content": herramientas.ejecutar(bloque.name, bloque.input)})
            self.historial.append({"role": "user", "content": resultados})
        return self._demasiados_pasos()
