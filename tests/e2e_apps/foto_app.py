import streamlit as st
from src.foto_ui import captar_fotos, ler_fotos

st.session_state.setdefault("v", 0)
with st.form("f"):
    fotos = captar_fotos("t", 3, st.session_state["v"])
    ok = st.form_submit_button("Enviar")
if ok:
    st.write(f"RECEBIDAS={len(fotos)} TAMANHOS={[len(f) for f in fotos]} STATE={len(ler_fotos('t', st.session_state['v']))}")
else:
    st.write("AGUARDANDO")
