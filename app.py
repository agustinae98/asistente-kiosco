"""
Versión web del asistente, hecha con Streamlit.

Uso:  streamlit run app.py      (se abre sola en el navegador)
"""
import os

import streamlit as st

# En Streamlit Community Cloud las claves se cargan en "Secrets": las pasamos a variables de entorno
try:
    for _clave, _valor in st.secrets.items():
        if isinstance(_valor, str):
            os.environ.setdefault(_clave, _valor)
except Exception:
    pass  # sin secrets: se usa el archivo .env

from asistente.agente import Asistente, falta_configurar

LIMITE_PREGUNTAS = int(os.environ.get("KIOSCO_LIMITE_PREGUNTAS", "20"))  # cuida la cuota gratis en la demo pública

st.set_page_config(page_title="Asistente del kiosco", page_icon="🤖", layout="centered")

NOMBRES = {
    "productos_para_reponer": "Revisando el stock",
    "resumen_ventas": "Sumando las ventas",
    "buscar_producto": "Buscando el producto",
    "consultar_sql": "Consultando la base de datos",
}
EJEMPLOS = [
    "¿Qué me falta reponer y cuánto me va a salir?",
    "¿Cuánto vendí esta semana comparado con la anterior?",
    "¿A qué hora se venden más cervezas?",
    "¿Cuánto stock de Coca-Cola me queda?",
]

st.markdown("""
<style>
  h1 { letter-spacing: 1px; }
  .stChatMessage { border-radius: 12px; }
</style>""", unsafe_allow_html=True)
st.title("🤖 Asistente del kiosco")
st.caption("Preguntale en español por tus ventas, ganancias y stock. La IA consulta la base del kiosco "
           "(datos de ejemplo) con sus herramientas.")

problema = falta_configurar()
if problema:
    st.error(problema)
    st.stop()

# La conversación se guarda en la sesión del navegador
if "asistente" not in st.session_state:
    st.session_state.asistente = Asistente()
    st.session_state.mensajes = []  # (rol, texto, herramientas usadas)

with st.sidebar:
    st.subheader("Probá preguntar")
    for ejemplo in EJEMPLOS:
        if st.button(ejemplo, width="stretch"):
            st.session_state.pendiente = ejemplo
    st.divider()
    if st.button("🧹 Empezar una charla nueva", width="stretch"):
        st.session_state.asistente.reiniciar()
        st.session_state.mensajes = []
        st.rerun()
    st.caption(f"IA: {st.session_state.asistente.proveedor} · {st.session_state.asistente.modelo}")
    st.caption("Hecho por [Agustina Acevedo](https://agustinae98.github.io/portfolio-agustina-acevedo/) con Python, "
               "SQLite y Streamlit · [Ver el código](https://github.com/agustinae98/asistente-kiosco)")

for rol, texto, usadas in st.session_state.mensajes:
    with st.chat_message(rol, avatar="🧑" if rol == "user" else "🤖"):
        if usadas:
            st.caption(" · ".join(f"🔧 {u}" for u in usadas))
        st.markdown(texto)

pregunta = st.chat_input("Escribí tu pregunta...") or st.session_state.pop("pendiente", None)
hechas = sum(1 for rol, _, _ in st.session_state.mensajes if rol == "user")
if pregunta and hechas >= LIMITE_PREGUNTAS:
    st.info(f"Esta demo permite {LIMITE_PREGUNTAS} preguntas por visita. ¡Gracias por probarla! 🙌")
    pregunta = None
if pregunta:
    st.session_state.mensajes.append(("user", pregunta, []))
    with st.chat_message("user", avatar="🧑"):
        st.markdown(pregunta)
    with st.chat_message("assistant", avatar="🤖"):
        usadas = []
        with st.status("Pensando...", expanded=False) as estado:
            def mostrar(nombre, datos):
                usadas.append(NOMBRES.get(nombre, nombre))
                estado.update(label=NOMBRES.get(nombre, nombre) + "...")
                if nombre == "consultar_sql":
                    st.code(datos.get("consulta", ""), language="sql")
            try:
                respuesta = st.session_state.asistente.preguntar(pregunta, mostrar)
                estado.update(label="Listo", state="complete")
            except Exception as e:
                if "429" in str(e) or "rate limit" in str(e).lower():
                    respuesta = "La IA gratuita está recibiendo muchas preguntas. Esperá un minuto y probá de nuevo 🙏"
                else:
                    respuesta = f"No pude conectarme con la IA: {e}"
                st.session_state.asistente.reiniciar()
                estado.update(label="Error", state="error")
        st.markdown(respuesta)
    st.session_state.mensajes.append(("assistant", respuesta, usadas))
