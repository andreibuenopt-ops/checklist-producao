"""Passo a passo do aplicativo, na tela e em PDF para baixar/imprimir."""
import streamlit as st

from src.auth import exigir_login
from src.guia_uso import SECOES, SUBTITULO, TITULO, gerar_pdf_guia
from src.models import obter_logo_bytes_com_fallback
from src.sidebar import mostrar_usuario_logado
from src.tema import aplicar_tema, desativar_traducao_automatica

st.set_page_config(page_title="Como usar", page_icon="📖", layout="centered")

desativar_traducao_automatica()
usuario = exigir_login()
aplicar_tema(usuario)
mostrar_usuario_logado(usuario)


@st.cache_data(ttl=3600, show_spinner=False)
def _pdf() -> bytes:
    return gerar_pdf_guia(obter_logo_bytes_com_fallback())


st.title("📖 Como usar")
st.caption(f"{TITULO} · {SUBTITULO}")
st.download_button("⬇️ Baixar o passo a passo em PDF", data=_pdf(), file_name="passo_a_passo_checklist.pdf",
                   mime="application/pdf", type="primary", use_container_width=True)

for i, (nome, abertura, passos) in enumerate(SECOES):
    with st.expander(nome, expanded=(i == 0)):
        if abertura:
            st.markdown(abertura)
        for p in passos:
            st.markdown(f"- {p}")
