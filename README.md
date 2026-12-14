# 🤖 Asistente con IA para el kiosco

Un **agente de IA** que responde en español preguntas sobre las ventas y el stock de un kiosco:
*"¿qué me falta reponer?"*, *"¿cuánto vendí esta semana?"*, *"¿a qué hora se venden más cervezas?"*.

Usa un modelo de IA con *tool use* (llamado a herramientas): la IA decide qué herramientas necesita,
consulta la base de datos del kiosco (SQLite) y arma la respuesta con números reales, sin inventar.

**Funciona gratis** con [Groq](https://console.groq.com) (modelos abiertos, sin tarjeta) y también con la
**API de Claude**: el mismo agente, dos proveedores.

**👉 [Probalo online](https://asistente-kiosco-oshdqfbfqrrhsxtpyaguyu.streamlit.app/)** (la app puede tardar unos segundos en despertarse)

Es el tercer proyecto de una serie:
1. [Control de stock · Kiosco](https://github.com/agustinae98/stock-kiosco): la app que registra las ventas.
2. [Dashboard de ventas · Kiosco](https://github.com/agustinae98/dashboard-kiosco): el análisis con Python y SQL.
3. **Asistente con IA**: le podés preguntar a los datos con tus propias palabras.

## Cómo funciona un agente

```
  Vos: "¿qué me falta reponer?"
        │
        ▼
  ┌──────────────┐   pide una herramienta    ┌──────────────────────────┐
  │   Modelo     │ ────────────────────────▶ │  Python ejecuta:         │
  │   de IA      │                           │  productos_para_reponer()│
  │              │ ◀──────────────────────── │  sobre la base SQLite    │
  └──────────────┘   le devolvemos el        └──────────────────────────┘
        │            resultado (JSON)
        ▼            ...y repite hasta tener todo lo que necesita
  "Tenés 6 productos bajo el mínimo. Lo más urgente son las galletitas de agua..."
```

La IA **no toca la base directamente**: solo puede pedir estas herramientas, que corren en Python
y abren la base en **modo solo lectura**:

| Herramienta | Para qué |
|---|---|
| `productos_para_reponer` | Qué está bajo el mínimo, cuántos días alcanza, cuánto pedir, a qué proveedor y cuánto cuesta |
| `resumen_ventas` | Ventas, tickets, ganancia, más vendidos y medios de pago entre dos fechas |
| `buscar_producto` | Stock, precio, costo, proveedor y ventas recientes de un producto |
| `consultar_sql` | Una consulta `SELECT` libre para preguntas que las otras no cubren (máx. 50 filas) |

El "bucle del agente" está en [`asistente/agente.py`](asistente/agente.py), comentado paso a paso.

## Cómo usarlo en tu compu

**1. Instalá lo necesario** (Python 3.10 o más nuevo):
```bash
pip install -r requirements.txt
```
La base de ejemplo se crea sola la primera vez (o con `python generar_datos.py`).

**2. Conseguí una clave GRATIS de Groq:** entrá a [console.groq.com/keys](https://console.groq.com/keys),
iniciá sesión con Google o GitHub y tocá **Create API Key**. No pide tarjeta.

**3. Guardá la clave.** Copiá `clave-api-ejemplo.txt` con el nombre `.env` (con el punto adelante y sin
extensión) y pegá tu clave:
```
GROQ_API_KEY=gsk_...
```
El archivo `.env` está en `.gitignore`: **nunca se sube a GitHub**.

> ¿Preferís Claude? En el `.env` poné `KIOSCO_PROVEEDOR=claude` y `ANTHROPIC_API_KEY=...`
> (la API de Claude es paga y se contrata aparte de la suscripción).

**4. Usalo:**
```bash
python chat.py          # en la terminal
streamlit run app.py    # versión web, se abre en el navegador
```

## Publicarlo gratis (demo online)
1. Subí el repositorio a GitHub (el `.env` no se sube).
2. Entrá a [share.streamlit.io](https://share.streamlit.io) con tu cuenta de GitHub → **Create app**.
3. Elegí el repositorio `asistente-kiosco`, la rama `main` y el archivo `app.py`.
4. En **Advanced settings → Secrets** pegá: `GROQ_API_KEY = "gsk_..."` y tocá **Deploy**.

La demo limita a 20 preguntas por visita para cuidar la cuota gratuita (se cambia con `KIOSCO_LIMITE_PREGUNTAS`).

## Ejemplos para probar
- ¿Qué me falta reponer y cuánto me va a salir el pedido?
- ¿Cuánto vendí esta semana comparado con la anterior?
- ¿Qué día de la semana vendo más helados?
- ¿Cuánto stock de Coca-Cola me queda y para cuántos días me alcanza?
- ¿Qué porcentaje de la gente paga con Mercado Pago?

## Tecnologías
- **Python**
- **LLMs con *tool use***: Groq (modelos abiertos, API compatible con OpenAI) y la API de Claude (Anthropic)
- **SQLite** y **SQL**
- **Streamlit** para la versión web

## Seguridad
- La base se abre en **solo lectura**: la IA puede consultar pero nunca modificar ni borrar datos.
- `consultar_sql` acepta una sola consulta `SELECT`/`WITH` y devuelve como máximo 50 filas.
- Si una herramienta falla, el error vuelve a la IA como mensaje para que corrija, sin romper el programa.
- Hay un tope de 8 pasos por pregunta, para que el agente nunca quede en un bucle.
- Las claves viven solo en el archivo `.env` (o en los *Secrets* de Streamlit), fuera de GitHub.

> Los datos son **de ejemplo**: simulan un año de ventas y el stock actual de un kiosco.

## Qué aprendí
- Cómo funciona un agente: el bucle de *tool use* entre la IA y el código.
- Hacer el agente independiente del proveedor: el mismo código funciona con dos APIs distintas.
- Diseñar herramientas con descripciones claras para que la IA sepa cuándo usar cada una.
- Escribir instrucciones de sistema que fijan el tono, las reglas y el contexto (la fecha, el esquema de la base).
- Poner límites de seguridad a lo que puede hacer una IA.

---
Hecho por **Agustina Acevedo** · [Portfolio](https://agustinae98.github.io/portfolio-agustina-acevedo/) · [GitHub](https://github.com/agustinae98)
