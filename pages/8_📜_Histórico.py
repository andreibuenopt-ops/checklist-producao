"""Histórico de checklists (somente leitura, todos os papéis) e assinatura
de checklists de turnos passados que ficaram sem assinar."""
from datetime import timedelta

import streamlit as st

from src.auth import exigir_login
from src.fotos import contar_fotos_por_checklist
from src.historico_ui import bloco_fotos_checklist, botao_pdf_checklist, renderizar_checklist_folha, renderizar_checklist_somente_leitura
from src.ecoresinator import concluir_ecoresinator, listar_pendentes_ecoresinator
from src.ecoresinator_hist import rotulo_turno
from src.ecoresinator_hist_ui import renderizar_historico_ecoresinator
from src.ecoresinator_ui import renderizar_ecoresinator_somente_leitura
from src.paradas import TIPOS_CURTOS, listar_paradas_periodo, obter_parada_completa
from src.paradas_ui import botao_pdf_parada, renderizar_parada_somente_leitura
from src.models import (
    concluir_checklist,
    dados_usuarios,
    listar_checklists_periodo,
    listar_pendentes_assinatura,
    listar_templates,
    obter_checklist_completo,
    nomes_usuarios,
    obter_logo_bytes_com_fallback,
)
from src.equipes_logica import filtrar_checklists
from src.equipes_ui import seletor_equipe
from src.sidebar import mostrar_usuario_logado
from src.tema import aplicar_tema, desativar_traducao_automatica
from src.turnos import LETRA_TURNO, NOME_TURNO, turno_e_data_referencia

st.set_page_config(page_title="Histórico", page_icon="📜", layout="wide")

desativar_traducao_automatica()
usuario = exigir_login()
aplicar_tema(usuario)
mostrar_usuario_logado(usuario)

st.title("📜 Histórico de checklists")

hoje_producao = turno_e_data_referencia().data_referencia

# Memória (cache) de 3 min: abrir/trocar de checklist não refaz as consultas ao
# Supabase. Ao assinar, ou no botão "Atualizar", o cache é limpo.
TTL = 180


@st.cache_data(ttl=TTL, show_spinner="Carregando…")
def _pendentes_cache(colaborador_id):
    return listar_pendentes_assinatura(colaborador_id=colaborador_id, incluir_vazios=True)


@st.cache_data(ttl=TTL, show_spinner=False)
def _periodo_cache(inicio, fim, template_id):
    return listar_checklists_periodo(inicio, fim, template_id=template_id)


@st.cache_data(ttl=TTL, show_spinner=False)
def _fotos_cache(ids: tuple):
    try:
        return contar_fotos_por_checklist(list(ids))
    except Exception:
        return {}


@st.cache_data(ttl=TTL, show_spinner="Abrindo…")
def _checklist_cache(checklist_id):
    return obter_checklist_completo(checklist_id, com_bytes=False)


if st.button("🔄 Atualizar dados", help="Os dados ficam em memória por 3 min. Use pra buscar agora."):
    st.cache_data.clear()
    st.rerun()
equipe_sel, indice_equipe = seletor_equipe("hist")
if equipe_sel:
    st.caption(f"👥 Mostrando só o que foi preenchido ou assinado por pessoas da **{equipe_sel['nome']}**.")
aba_hist, aba_pend, aba_eco, aba_par = st.tabs(["📜 Histórico", "✍️ Pendentes de assinatura", "🧪 Ecoresinator", "🛑 Paradas"])


def _rotulo(c: dict, pessoas: dict | None = None) -> str:
    d = str(c["data"])[:10]
    dia = f"{d[8:10]}/{d[5:7]}"
    turno = f"{LETRA_TURNO.get(c['turno_id'], '')} {NOME_TURNO.get(c['turno_id'], '')}"
    if c["status"] != "completo":
        marca = "🟡 sem assinatura"
    elif c.get("incompleto"):
        marca = "⚠️ incompleto"
    else:
        marca = "✅"
    area = (c.get("checklist_templates") or {}).get("area", "-")
    quem = (pessoas or {}).get(c.get("colaborador_id")) or {}
    pessoa = f" · {quem['nome'].split()[0]}" + (f" (Turma {quem['turma']})" if quem.get("turma") else "") if quem.get("nome") else ""
    return f"{dia} · {turno} · {area} · {marca}{pessoa}"


# ---------------------------------------------------------------------
# Histórico
# ---------------------------------------------------------------------
with aba_hist:
    templates = listar_templates()
    nomes_areas = {"Todas as áreas": None, **{t["area"] + " — " + t["codigo"]: t["id"] for t in templates}}

    c1, c2, c3, c4 = st.columns([2, 2, 1, 1])
    area_sel = c1.selectbox("Área", list(nomes_areas.keys()), key="hist_area")
    periodo = c2.date_input(
        "Período (dia de produção)",
        value=(hoje_producao - timedelta(days=3), hoje_producao),
        max_value=hoje_producao, key="hist_periodo",
    )
    turno_sel = c3.selectbox("Turno", ["Todos", "A Manhã", "B Tarde", "C Noite"], key="hist_turno",
                             help="Horário em que o checklist foi feito.")
    turma_sel = c4.selectbox("Turma", ["Todas", "A", "B", "C", "D"], key="hist_turma",
                             help="Turma fixa do colaborador que preencheu (cadastro).")

    if not (isinstance(periodo, (tuple, list)) and len(periodo) == 2):
        st.info("Escolha a data inicial e a final.")
    else:
        inicio, fim = periodo
        linhas = [
            c for c in _periodo_cache(inicio, fim, nomes_areas[area_sel])
            if c["status"] != "pendente"
        ]
        if turno_sel != "Todos":
            alvo = {"A Manhã": 1, "B Tarde": 2, "C Noite": 3}[turno_sel]
            linhas = [c for c in linhas if c["turno_id"] == alvo]
        if indice_equipe is not None:
            linhas = filtrar_checklists(linhas, indice_equipe)

        pessoas = dados_usuarios({c.get("colaborador_id") for c in linhas})
        if turma_sel != "Todas":
            linhas = [c for c in linhas if (pessoas.get(c.get("colaborador_id")) or {}).get("turma") == turma_sel]

        n_fotos = _fotos_cache(tuple(c["id"] for c in linhas)) if linhas else {}
        so_fotos = st.checkbox("📷 Só os que têm fotos", key="hist_so_fotos")
        if so_fotos:
            linhas = [c for c in linhas if n_fotos.get(c["id"])]

        if not linhas:
            st.info("Nenhum checklist nesse filtro.")
        else:
            st.caption(f"{len(linhas)} checklist(s) encontrado(s). 📷 = tem fotos.")
            escolhido = st.selectbox(
                "Abrir checklist", options=linhas, key="hist_escolhido",
                format_func=lambda c: _rotulo(c, pessoas) + (f" · 📷{n_fotos[c['id']]}" if n_fotos.get(c["id"]) else ""),
            )
            dados_ck = _checklist_cache(escolhido["id"])
            renderizar_checklist_folha(dados_ck)
            bloco_fotos_checklist(dados_ck, "hist")
            botao_pdf_checklist(escolhido["id"], obter_logo_bytes_com_fallback(), obter_checklist_completo, "hist")

# ---------------------------------------------------------------------
# Pendentes de assinatura (turnos que já acabaram)
# ---------------------------------------------------------------------
with aba_pend:
    st.caption(
        "Checklists de turnos que já acabaram e ficaram sem assinatura. Ao assinar aqui, o checklist "
        "**conta no dia em que foi feito**, não no dia da assinatura. Se ainda houver perguntas sem "
        "resposta, ele é assinado como **incompleto** (fica marcado)."
    )
    so_meus = usuario.papel == "producao"
    pendentes = _pendentes_cache(usuario.id if so_meus else None)
    if so_meus:
        st.caption("Mostrando os checklists que você preencheu.")
    if indice_equipe is not None:
        pendentes = filtrar_checklists(pendentes, indice_equipe)
    vazios = [c for c in pendentes if c.get("vazio")]
    pendentes = [c for c in pendentes if not c.get("vazio")]
    if vazios:
        with st.expander(f"ℹ️ {len(vazios)} checklist(s) abertos SEM nenhuma resposta (não entram aqui)"):
            st.caption(
                "Foram abertos mas ninguém respondeu nada, então não há o que assinar (assinar em branco "
                "contaria como feito sem ter sido). Eles aparecem na aba Histórico como \"sem assinatura\"."
            )
            _pessoas_v = dados_usuarios({c.get("colaborador_id") for c in vazios})
            for c in vazios:
                st.write(f"• {_rotulo(c, _pessoas_v)}")

    if not pendentes:
        st.success("Nenhum checklist pendente de assinatura. ✅")
    else:
        pessoas_pend = dados_usuarios({c.get("colaborador_id") for c in pendentes})

        def _rotulo_pendente(c):
            extra = f" — faltam {c['faltando']}" if c["faltando"] else ""
            return f"{_rotulo(c, pessoas_pend)}{extra}"

        pend = st.selectbox("Checklist pendente", options=pendentes, format_func=_rotulo_pendente, key="pend_sel")
        renderizar_checklist_somente_leitura(_checklist_cache(pend["id"]), resumido=True)

        if pend.get("lista_faltando"):
            with st.expander(f"Ver as {len(pend['lista_faltando'])} perguntas sem resposta"):
                for f in pend["lista_faltando"]:
                    st.write(f"• Ronda {f['horario']} — {'↳ ' if f['filha'] else ''}{f['pergunta']}")
        if pend["faltando"]:
            st.warning(
                f"⚠️ Faltam {pend['faltando']} de {pend['esperadas']} respostas. Se assinar agora, "
                "o checklist conta como realizado, mas fica marcado como **incompleto**."
            )
        comentario = st.text_area(
            "Comentário (opcional)", value=pend.get("comentario") or "", key=f"pend_coment_{pend['id']}",
        )
        if st.button("✅ Assinar e concluir", type="primary", key=f"pend_assinar_{pend['id']}"):
            concluir_checklist(pend["id"], usuario.id, comentario.strip(), incompleto=pend["faltando"] > 0)
            st.cache_data.clear()
            st.success("Checklist assinado. ✅")
            st.rerun()

    # ---- Ecoresinator: mesma regra (turno encerrado + algum registro + sem assinatura) ----
    st.divider()
    st.markdown("#### 🧪 Ecoresinator pendente de assinatura")
    try:
        pend_eco = listar_pendentes_ecoresinator(usuario.id if so_meus else None)
    except Exception:
        pend_eco = []
        st.caption("Não consegui carregar as pendências do Ecoresinator agora.")
    if indice_equipe is not None:
        pend_eco = filtrar_checklists(pend_eco, indice_equipe)
    vazias_eco = [r for r in pend_eco if r.get("vazio")]
    pend_eco = [r for r in pend_eco if not r.get("vazio")]
    if vazias_eco:
        with st.expander(f"ℹ️ {len(vazias_eco)} rotina(s) abertas SEM foto nem leitura (não entram aqui)"):
            st.caption("Foram abertas, mas ninguém enviou foto nem digitou leitura — não há o que assinar. "
                       "Se a foto foi enviada e mesmo assim cai aqui, rode `sql/migration_ecoresinator_fotos.sql` no Supabase.")
            for r in vazias_eco:
                d = str(r["data"])[:10]
                st.write(f"• {d[8:10]}/{d[5:7]} · {rotulo_turno(r['turno_id'])}")
    if not pend_eco:
        st.success("Nenhum Ecoresinator pendente de assinatura. ✅")
    else:
        def _rotulo_eco(r):
            d = str(r["data"])[:10]
            return f"{d[8:10]}/{d[5:7]} · {rotulo_turno(r['turno_id'])} · 🟡 sem assinatura" + (" (turno atual)" if r.get("turno_atual") else "")

        eco_sel = st.selectbox("Rotina pendente", pend_eco, format_func=_rotulo_eco, key="pend_eco_sel")
        _nomes_e = nomes_usuarios((eco_sel.get("colaborador_id"), eco_sel.get("supervisor_id")))
        renderizar_ecoresinator_somente_leitura(eco_sel, NOME_TURNO[eco_sel["turno_id"]], _nomes_e)
        com_eco = st.text_area("Comentário (opcional)", value=eco_sel.get("comentario") or "", key=f"pend_eco_com_{eco_sel['id']}")
        if st.button("✅ Assinar e concluir (Ecoresinator)", type="primary", key=f"pend_eco_ass_{eco_sel['id']}"):
            concluir_ecoresinator(eco_sel["id"], usuario.id, com_eco.strip())
            st.cache_data.clear()
            st.success("Ecoresinator assinado. ✅")
            st.rerun()

# ---------------------------------------------------------------------
# Ecoresinator (histórico: grade dia × turno, abrir registro, PDF)
# ---------------------------------------------------------------------
with aba_eco:
    renderizar_historico_ecoresinator()

# ---------------------------------------------------------------------
# Paradas de linha (histórico)
# ---------------------------------------------------------------------
with aba_par:
    p1, p2 = st.columns([2, 1])
    per_par = p1.date_input(
        "Período (dia de produção)", value=(hoje_producao - timedelta(days=7), hoje_producao),
        max_value=hoje_producao, key="par_periodo",
    )
    tipo_sel = p2.selectbox("Tipo", ["Todos", *TIPOS_CURTOS], format_func=lambda t: t if t == "Todos" else TIPOS_CURTOS[t], key="par_tipo")
    if not (isinstance(per_par, (tuple, list)) and len(per_par) == 2):
        st.info("Escolha a data inicial e a final.")
    else:
        paradas_hist = listar_paradas_periodo(per_par[0], per_par[1], None if tipo_sel == "Todos" else tipo_sel)
        if indice_equipe is not None:
            paradas_hist = filtrar_checklists(paradas_hist, indice_equipe)
        if not paradas_hist:
            st.info("Nenhuma parada registrada nesse filtro.")
        else:
            st.caption(f"{len(paradas_hist)} parada(s) encontrada(s).")

            def _rotulo_parada(pr):
                d = str(pr["data"])[:10]
                turno = f"{LETRA_TURNO.get(pr['turno_id'], '')} {NOME_TURNO.get(pr['turno_id'], '')}"
                estado = "✅" if pr["status"] == "completo" else "🟡 em andamento"
                return f"{d[8:10]}/{d[5:7]} · {turno} · {TIPOS_CURTOS[pr['tipo']]} · {str(pr['iniciada_em'])[11:16]} · {estado}"

            parada_escolhida = st.selectbox("Abrir parada", paradas_hist, format_func=_rotulo_parada, key="par_escolhida")
            renderizar_parada_somente_leitura(obter_parada_completa(parada_escolhida["id"], com_bytes=False))
            botao_pdf_parada(parada_escolhida["id"], obter_logo_bytes_com_fallback(), "hist")
