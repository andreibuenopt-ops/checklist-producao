"""Acesso a dados (Supabase): templates, checklists, respostas, dashboard,
usuários e sugestões de itens.
"""
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from postgrest.exceptions import APIError

from src.db import supabase
from src.fotos import agrupar_por_item, carregar_bytes, listar_fotos, remover_fotos
from src.itens import contar_esperadas, faltando_fotos, faltando_respostas, listar_faltando
from src.turnos import chave_ordem, turno_anterior, turno_e_data_referencia


# =====================================================================
# Helpers
# =====================================================================
def _slugify(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^\w\s-]", "", texto).strip().lower()
    return re.sub(r"[\s_]+", "-", texto)


def _todas_as_linhas(construir_query, tamanho: int = 1000) -> list:
    """O Supabase devolve no máximo 1000 linhas por consulta — sem paginar,
    qualquer relatório com mais que isso fica SILENCIOSAMENTE truncado.
    `construir_query` é uma função sem argumentos que devolve a query já
    montada (com .order(...) pra paginação estável); aqui só aplica .range()."""
    linhas, inicio = [], 0
    while True:
        lote = construir_query().range(inicio, inicio + tamanho - 1).execute().data
        linhas.extend(lote)
        if len(lote) < tamanho:
            return linhas
        inicio += tamanho


# =====================================================================
# Setores / Turnos
# =====================================================================
def listar_setores():
    return supabase.table("setores_processo").select("*").order("ordem").execute().data


def editar_setor_nome(setor_id: int, nome: str):
    """Renomeia o setor/processo formal — usado como cabeçalho de
    agrupamento em Gerar QRCodes, Preencher Checklist (seleção manual) e
    Dashboard. Diferente de atualizar_nome_exibicao(): isso muda o nome
    em TODO o sistema, não só a etiqueta de um checklist específico.
    Só faz sentido quando o setor tem pouco (ou nenhum) outro checklist
    dividindo o mesmo agrupamento."""
    supabase.table("setores_processo").update({"nome": nome.strip()}).eq("id", setor_id).execute()


def criar_setor(nome: str) -> dict:
    """Cria um setor/processo novo. id e ordem não são automáticos
    (smallint manual na tabela) — pega o próximo disponível."""
    setores = listar_setores()
    novo_id = max((s["id"] for s in setores), default=0) + 1
    novo_ordem = max((s["ordem"] for s in setores), default=0) + 1
    res = supabase.table("setores_processo").insert({
        "id": novo_id, "nome": nome.strip(), "ordem": novo_ordem,
    }).execute()
    return res.data[0]


def mudar_setor_checklist(template_id: str, setor_id: int):
    supabase.table("checklist_templates").update({"setor_id": setor_id}).eq("id", template_id).execute()


def mover_para_setor_proprio(template_id: str, nome_setor: str) -> dict:
    """Separa esse checklist num setor novo, exclusivo pra ele — sem
    afetar o setor antigo nem os outros checklists que ficaram nele.
    Resolve o caso de checklist "perdido" dentro de um setor genérico
    (ex.: Sifter dentro de Silo de Cavaco)."""
    novo_setor = criar_setor(nome_setor)
    mudar_setor_checklist(template_id, novo_setor["id"])
    return novo_setor


def listar_turnos():
    return supabase.table("turnos").select("*").order("ordem").execute().data


# =====================================================================
# Equipamentos — catálogo de área/equipamento específico por setor,
# mantido pelo master (Administração → Áreas/Equipamentos). Usado como
# campo "área" na criação de um checklist.
# =====================================================================
def listar_equipamentos(setor_id: int | None = None, apenas_ativos: bool = True):
    q = supabase.table("equipamentos").select("*")
    if setor_id is not None:
        q = q.eq("setor_id", setor_id)
    if apenas_ativos:
        q = q.eq("ativo", True)
    return q.order("ordem").execute().data


def criar_equipamento(setor_id: int, nome: str):
    return supabase.table("equipamentos").insert({
        "setor_id": setor_id, "nome": nome.strip(),
    }).execute()


def remover_equipamento(equipamento_id: str):
    supabase.table("equipamentos").delete().eq("id", equipamento_id).execute()


def alternar_equipamento(equipamento_id: str, ativo: bool):
    supabase.table("equipamentos").update({"ativo": ativo}).eq("id", equipamento_id).execute()


# =====================================================================
# Templates (checklists) — CRUD completo, usado pelo master na Administração
# =====================================================================
def listar_templates(apenas_ativos: bool = True):
    q = supabase.table("checklist_templates").select("*, setores_processo(nome, ordem), equipamentos(nome)")
    if apenas_ativos:
        q = q.eq("ativo", True)
    return q.order("ordem_processo").execute().data


def buscar_template_por_slug(slug: str):
    res = (
        supabase.table("checklist_templates")
        .select("*, setores_processo(nome, ordem), equipamentos(nome)")
        .eq("slug", slug)
        .eq("ativo", True)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def criar_template(
    codigo: str, titulo: str, setor_id: int, revisao: str = "", observacao: str = "",
    equipamento_id: str | None = None, tipo_area: str = "interno",
):
    setor = next(s for s in listar_setores() if s["id"] == setor_id)
    area = setor["nome"]
    if equipamento_id:
        equipamento = next(e for e in listar_equipamentos(setor_id, apenas_ativos=False) if e["id"] == equipamento_id)
        area = equipamento["nome"]

    res = supabase.table("checklist_templates").insert({
        "codigo": codigo,
        "titulo": titulo,
        "area": area,
        "slug": _slugify(titulo),
        "setor_id": setor_id,
        "equipamento_id": equipamento_id,
        "tipo_area": tipo_area,
        "ordem_processo": setor["ordem"] * 10,
        "revisao": revisao,
        "observacao": observacao,
    }).execute()
    return res.data[0]


def desativar_template(template_id: str):
    supabase.table("checklist_templates").update({"ativo": False}).eq("id", template_id).execute()


def reativar_template(template_id: str):
    supabase.table("checklist_templates").update({"ativo": True}).eq("id", template_id).execute()


def atualizar_nome_exibicao(template_id: str, area: str):
    """Nome que aparece no QR (etiqueta/cartaz) e na "Área" do checklist —
    independente do setor formal (setor_id), que continua controlando o
    agrupamento por processo em todo o resto do sistema. Editar aqui NÃO
    reclassifica o checklist, só troca o rótulo mostrado."""
    supabase.table("checklist_templates").update({"area": area.strip()}).eq("id", template_id).execute()


# =====================================================================
# Itens de inspeção
# =====================================================================
class ItemSemMigracao(Exception):
    """A coluna `ativo` de checklist_template_itens ainda não existe (rodar sql/migration_item_ativo.sql)."""


_ITEM_TEM_ATIVO = False


def _item_tem_ativo() -> bool:
    """Existe a coluna `ativo` em checklist_template_itens? (só guarda o 'sim': antes da migração
    o app continua funcionando como antes)."""
    global _ITEM_TEM_ATIVO
    if _ITEM_TEM_ATIVO:
        return True
    try:
        supabase.table("checklist_template_itens").select("ativo").limit(1).execute()
    except APIError:
        return False
    _ITEM_TEM_ATIVO = True
    return True


def listar_itens(template_id: str, incluir_inativos: bool = False):
    """Perguntas do checklist. Por padrão só as ativas (o que se preenche hoje). Para MOSTRAR histórico
    e para calcular a próxima ordem, use incluir_inativos=True."""
    q = supabase.table("checklist_template_itens").select("*").eq("template_id", template_id)
    if not incluir_inativos and _item_tem_ativo():
        q = q.neq("ativo", False)
    return q.order("ordem").execute().data


def adicionar_itens(template_id: str, perguntas: list[str], criticidade: str = "media", tipo_resposta: str = "sim_nao",
                    pai_item_id: str | None = None, exige_foto: bool = False, subtema: str = ""):
    """`subtema` agrupa perguntas sob um título (precisa de sql/migration_subtema.sql). `pai_item_id` cria SUB-perguntas (aparecem só quando o pai é
    respondido "Sim"); `exige_foto` = não conclui sem foto da resposta."""
    itens_atuais = listar_itens(template_id, incluir_inativos=True)
    proxima_ordem = max((i["ordem"] for i in itens_atuais), default=0)
    payload = [
        {
            "template_id": template_id, "ordem": proxima_ordem + i, "pergunta": p,
            "criticidade": criticidade, "tipo_resposta": tipo_resposta,
            "pai_item_id": pai_item_id, "exige_foto": exige_foto,
            **({"subtema": subtema.strip()} if subtema and subtema.strip() else {}),
        }
        for i, p in enumerate((p.strip() for p in perguntas if p.strip()), start=1)
    ]
    if payload:
        supabase.table("checklist_template_itens").insert(payload).execute()


def _contar_por_item(tabela: str, item_ids: list) -> int:
    res = supabase.table(tabela).select("id", count="exact").in_("item_id", item_ids).limit(1).execute()
    return res.count or 0


def _ids_com_filhas(item_id: str) -> list:
    filhas = supabase.table("checklist_template_itens").select("id").eq("pai_item_id", item_id).execute().data
    return [item_id] + [f["id"] for f in filhas]


def remover_item(item_id: str) -> str:
    """Tira a pergunta do checklist SEM perder histórico e sem travar:
    - já tem respostas/fotos gravadas -> DESATIVA (some do checklist novo; o histórico continua
      mostrando; dá para restaurar). Devolve "desativado".
    - nunca foi respondida -> apaga de vez. Devolve "excluido".
    As sub-perguntas vão junto."""
    ids = _ids_com_filhas(item_id)
    if _contar_por_item("checklist_respostas", ids) or _contar_por_item("checklist_fotos", ids):
        if not _item_tem_ativo():
            raise ItemSemMigracao("Rode sql/migration_item_ativo.sql no Supabase para poder remover perguntas com histórico.")
        supabase.table("checklist_template_itens").update({"ativo": False}).in_("id", ids).execute()
        return "desativado"
    supabase.table("checklist_sugestoes").update({"item_id": None}).in_("item_id", ids).execute()
    supabase.table("checklist_template_itens").delete().in_("id", ids).execute()
    return "excluido"


def restaurar_item(item_id: str):
    """Desfaz a remoção de uma pergunta desativada (e das sub-perguntas dela)."""
    supabase.table("checklist_template_itens").update({"ativo": True}).in_("id", _ids_com_filhas(item_id)).execute()


def editar_item(item_id: str, pergunta: str, criticidade: str, tipo_resposta: str = "sim_nao", exige_foto: bool = False):
    supabase.table("checklist_template_itens").update({
        "pergunta": pergunta.strip(),
        "criticidade": criticidade,
        "tipo_resposta": tipo_resposta,
        "exige_foto": exige_foto,
    }).eq("id", item_id).execute()


# =====================================================================
# Horários de verificação por turno — definidos pelo master, um por turno
# =====================================================================
def listar_horarios(template_id: str, turno_id: int):
    return (
        supabase.table("checklist_template_horarios")
        .select("*")
        .eq("template_id", template_id)
        .eq("turno_id", turno_id)
        .order("ordem")
        .execute()
        .data
    )


def listar_horarios_todos_turnos(template_id: str):
    return (
        supabase.table("checklist_template_horarios")
        .select("*, turnos(nome, ordem)")
        .eq("template_id", template_id)
        .order("turno_id")
        .execute()
        .data
    )


def definir_horarios_turnos(template_id: str, horarios_por_turno: dict):
    """horarios_por_turno: {turno_id: 'HH:MM'} — um horário de checagem por turno."""
    payload = [
        {"template_id": template_id, "turno_id": turno_id, "horario": horario, "ordem": 1}
        for turno_id, horario in horarios_por_turno.items() if horario
    ]
    if payload:
        supabase.table("checklist_template_horarios").upsert(
            payload, on_conflict="template_id,turno_id,horario"
        ).execute()


def _contar(tabela: str, horario_id: str) -> int:
    res = supabase.table(tabela).select("id", count="exact").eq("horario_id", horario_id).limit(1).execute()
    return res.count or 0


def remover_horario(horario_id: str, apagar_historico: bool = False) -> str | None:
    """Remove uma ronda. Se ela já tem respostas/fotos/justificativas gravadas
    em checklists, o banco NÃO deixa apagar (histórico aponta pra ela): sem
    `apagar_historico` devolve uma mensagem explicando; com ele, apaga também
    esse histórico da ronda e remove. None = removido."""
    n_resp = _contar("checklist_respostas", horario_id)
    n_fotos = _contar("checklist_fotos", horario_id)
    n_just = _contar("checklist_justificativas_atraso", horario_id)
    if (n_resp or n_fotos or n_just) and not apagar_historico:
        return (
            f"Essa ronda já tem histórico gravado ({n_resp} respostas, {n_fotos} fotos). "
            "Remover apaga também esse histórico dela."
        )
    if n_fotos:
        fotos = supabase.table("checklist_fotos").select("id, caminho").eq("horario_id", horario_id).execute().data
        remover_fotos(fotos)
    supabase.table("checklist_justificativas_atraso").delete().eq("horario_id", horario_id).execute()
    supabase.table("checklist_respostas").delete().eq("horario_id", horario_id).execute()
    supabase.table("checklist_template_horarios").delete().eq("id", horario_id).execute()
    return None


MAX_HORARIOS_POR_TURNO = 6


def adicionar_horario(template_id: str, turno_id: int, horario: str) -> str | None:
    """Adiciona mais uma ronda (horário) num turno já existente do
    checklist. Devolve uma mensagem de erro (string) se não der — None
    se deu certo. Limite de MAX_HORARIOS_POR_TURNO por turno."""
    existentes = (
        supabase.table("checklist_template_horarios")
        .select("id, ordem")
        .eq("template_id", template_id)
        .eq("turno_id", turno_id)
        .execute()
        .data
    )
    if len(existentes) >= MAX_HORARIOS_POR_TURNO:
        return f"Esse turno já tem o máximo de {MAX_HORARIOS_POR_TURNO} horários."
    proxima_ordem = max((e["ordem"] for e in existentes), default=0) + 1
    try:
        supabase.table("checklist_template_horarios").insert({
            "template_id": template_id, "turno_id": turno_id,
            "horario": horario, "ordem": proxima_ordem,
        }).execute()
    except Exception as e:
        if "duplicate" in str(e).lower() or "unique" in str(e).lower():
            return "Esse turno já tem uma ronda nesse mesmo horário."
        raise
    return None


def editar_horario(horario_id: str, novo_horario: str):
    supabase.table("checklist_template_horarios").update({
        "horario": novo_horario,
    }).eq("id", horario_id).execute()


# =====================================================================
# Checklists (instâncias diárias por turno)
# =====================================================================
def obter_ou_criar_checklist(template_id: str, turno_id: int, data_referencia: date):
    existente = (
        supabase.table("checklists")
        .select("*")
        .eq("template_id", template_id)
        .eq("turno_id", turno_id)
        .eq("data", data_referencia.isoformat())
        .limit(1)
        .execute()
    )
    if existente.data:
        return existente.data[0]

    novo = supabase.table("checklists").insert({
        "template_id": template_id,
        "turno_id": turno_id,
        "data": data_referencia.isoformat(),
    }).execute()
    return novo.data[0]


def buscar_checklist(checklist_id: str):
    res = supabase.table("checklists").select("*").eq("id", checklist_id).limit(1).execute()
    return res.data[0] if res.data else None


def definir_colaborador(checklist_id: str, usuario_id: str):
    checklist = buscar_checklist(checklist_id)
    if checklist and checklist.get("colaborador_id"):
        return
    supabase.table("checklists").update({
        "colaborador_id": usuario_id,
        "status": "em_andamento",
    }).eq("id", checklist_id).execute()


def concluir_checklist(checklist_id: str, supervisor_id: str, comentario: str, incompleto: bool = False):
    """`incompleto=True` marca um checklist assinado com perguntas ainda
    sem resposta (caso da assinatura no dia seguinte). Conta como
    realizado, mas fica sinalizado."""
    supabase.table("checklists").update({
        "supervisor_id": supervisor_id,
        "comentario": comentario,
        "status": "completo",
        "incompleto": incompleto,
        "concluido_em": "now()",
    }).eq("id", checklist_id).execute()


# =====================================================================
# Respostas
# =====================================================================
def listar_respostas(checklist_id: str) -> dict:
    """Retorna {(item_id, horario_id): {"resposta": ..., "observacao": ...}}.

    "observacao" é o relato específico daquele item (preenchido quando a
    resposta é "Não") — diferente do campo "comentario" geral do checklist.
    """
    res = (
        supabase.table("checklist_respostas")
        .select("item_id, horario_id, resposta, observacao")
        .eq("checklist_id", checklist_id)
        .execute()
    )
    return {
        (r["item_id"], r["horario_id"]): {
            "resposta": r["resposta"],
            "observacao": r.get("observacao") or "",
        }
        for r in res.data
    }


def salvar_resposta(checklist_id: str, item_id: str, horario_id: str, resposta: str, usuario_id: str, observacao: str = ""):
    supabase.table("checklist_respostas").upsert({
        "checklist_id": checklist_id,
        "item_id": item_id,
        "horario_id": horario_id,
        "resposta": resposta,
        "observacao": observacao or "",
        "respondido_por": usuario_id,
        "respondido_em": "now()",
    }, on_conflict="checklist_id,item_id,horario_id").execute()


def salvar_respostas_em_lote(respostas: list[dict]) -> int:
    """Grava várias respostas numa ÚNICA chamada ao Supabase (1 upsert com
    N linhas), em vez de 1 chamada por clique. Usada pelo botão 'Atualizar'
    do preenchimento — evita travar a tela a cada resposta marcada.

    respostas: lista de dicts com checklist_id, item_id, horario_id,
    resposta, respondido_por. Retorna quantas linhas foram gravadas.
    """
    if not respostas:
        return 0
    payload = [{**r, "respondido_em": "now()"} for r in respostas]
    supabase.table("checklist_respostas").upsert(
        payload, on_conflict="checklist_id,item_id,horario_id"
    ).execute()
    return len(payload)


def remover_respostas(checklist_id: str, horario_id: str, item_ids: list[str]):
    """Apaga respostas de itens numa ronda (sub-perguntas de uma parada que
    foi desmarcada de "Sim" pra "Não")."""
    if item_ids:
        supabase.table("checklist_respostas").delete() \
            .eq("checklist_id", checklist_id).eq("horario_id", horario_id).in_("item_id", item_ids).execute()


# =====================================================================
# Justificativa de atraso (ronda concluída com >1h de atraso)
# =====================================================================
def listar_justificativas_atraso(checklist_id: str) -> dict:
    """Retorna {horario_id: justificativa} das rondas atrasadas já
    justificadas nesse checklist."""
    res = (
        supabase.table("checklist_justificativas_atraso")
        .select("horario_id, justificativa")
        .eq("checklist_id", checklist_id)
        .execute()
    )
    return {r["horario_id"]: r["justificativa"] for r in res.data}


def salvar_justificativa_atraso(checklist_id: str, horario_id: str, justificativa: str, usuario_id: str):
    supabase.table("checklist_justificativas_atraso").upsert({
        "checklist_id": checklist_id,
        "horario_id": horario_id,
        "justificativa": justificativa,
        "registrado_por": usuario_id,
        "registrado_em": "now()",
    }, on_conflict="checklist_id,horario_id").execute()


# =====================================================================
# Dashboard
# =====================================================================
SELECT_CHECKLIST = "*, checklist_templates(titulo, area, codigo, tipo_area), turnos(nome)"


def buscar_checklist_por_chave(template_id: str, turno_id: int, data_ref: date) -> dict | None:
    res = (
        supabase.table("checklists")
        .select(SELECT_CHECKLIST)
        .eq("template_id", template_id)
        .eq("turno_id", turno_id)
        .eq("data", data_ref.isoformat())
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def checklist_anterior(template_id: str, turno_id: int, data_ref: date) -> dict | None:
    """Checklist do TURNO ANTERIOR da mesma área (sequência do dia: C, A, B).
    None se ainda não existe registro."""
    turno_ant, data_ant = turno_anterior(turno_id, data_ref)
    return buscar_checklist_por_chave(template_id, turno_ant, data_ant)


def listar_checklists_periodo(inicio: date, fim: date, template_id: str | None = None, status: str | None = None) -> list:
    def montar():
        q = (
            supabase.table("checklists")
            .select(SELECT_CHECKLIST)
            .gte("data", inicio.isoformat())
            .lte("data", fim.isoformat())
        )
        if template_id:
            q = q.eq("template_id", template_id)
        if status:
            q = q.eq("status", status)
        return q.order("data", desc=True).order("id")
    return _todas_as_linhas(montar)


def listar_pendentes_assinatura(colaborador_id: str | None = None, dias: int = 30, incluir_vazios: bool = False) -> list:
    """Checklists de turnos que JÁ ACABARAM, com respostas, mas sem
    assinatura (status em_andamento). Cada item vem com 'respondidas',
    'esperadas' e 'faltando' pra mostrar se vai ficar incompleto.
    Checklist aberto mas sem nenhuma resposta fica de fora — assinar em
    branco contaria como realizado sem ter sido feito. Com `incluir_vazios`
    esses abertos-sem-resposta também voltam (marcados vazio=True) só para
    a tela EXPLICAR por que não dá para assinar."""
    atual = turno_e_data_referencia()
    inicio = atual.data_referencia - timedelta(days=dias)

    def montar():
        q = (
            supabase.table("checklists")
            .select(SELECT_CHECKLIST)
            .eq("status", "em_andamento")
            .gte("data", inicio.isoformat())
        )
        if colaborador_id:
            q = q.eq("colaborador_id", colaborador_id)
        return q.order("data", desc=True).order("id")

    chave_atual = chave_ordem(atual.turno_id, atual.data_referencia)
    passados = [
        c for c in _todas_as_linhas(montar)
        if chave_ordem(c["turno_id"], date.fromisoformat(str(c["data"])[:10])) < chave_atual
    ]

    saida = []
    if not passados:
        return saida

    # Tudo em lote (poucas consultas), em vez de 2-4 consultas POR checklist.
    ids = [c["id"] for c in passados]
    respostas_por_ck: dict = {}
    fotos_por_ck: dict = {}
    for i in range(0, len(ids), 40):
        lote = ids[i:i + 40]
        for r in _todas_as_linhas(lambda: (
            supabase.table("checklist_respostas")
            .select("id, checklist_id, item_id, horario_id, resposta, observacao")
            .in_("checklist_id", lote).order("id")
        )):
            respostas_por_ck.setdefault(r["checklist_id"], {})[(r["item_id"], r["horario_id"])] = {
                "resposta": r["resposta"], "observacao": r["observacao"],
            }
        for f in _todas_as_linhas(lambda: (
            supabase.table("checklist_fotos")
            .select("id, checklist_id, item_id, horario_id, caminho, enviado_em")
            .in_("checklist_id", lote).order("id")
        )):
            fotos_por_ck.setdefault(f["checklist_id"], []).append(f)

    if incluir_vazios:
        saida += [
            {**c, "respondidas": 0, "esperadas": None, "faltando_foto": 0, "lista_faltando": [], "faltando": 0, "vazio": True}
            for c in passados if not respostas_por_ck.get(c["id"])
        ]
    com_resposta = [c for c in passados if respostas_por_ck.get(c["id"])]
    template_ids = list({c["template_id"] for c in com_resposta})
    itens_por_template: dict = {}
    horarios_por_chave: dict = {}
    if template_ids:
        def _q_itens():
            q = supabase.table("checklist_template_itens").select("*").in_("template_id", template_ids)
            if _item_tem_ativo():
                q = q.neq("ativo", False)       # pergunta removida não conta como "faltando"
            return q.order("ordem").order("id")

        for it in _todas_as_linhas(_q_itens):
            itens_por_template.setdefault(it["template_id"], []).append(it)
        for h in _todas_as_linhas(lambda: (
            supabase.table("checklist_template_horarios").select("*")
            .in_("template_id", template_ids).order("ordem").order("id")
        )):
            horarios_por_chave.setdefault((h["template_id"], h["turno_id"]), []).append(h)

    for c in com_resposta:
        respostas = respostas_por_ck[c["id"]]
        tid = c["template_id"]
        itens = itens_por_template.get(tid, [])
        horarios = horarios_por_chave.get((tid, c["turno_id"]), [])

        sem_resposta = faltando_respostas(itens, respostas, horarios)
        sem_foto = faltando_fotos(itens, respostas, agrupar_por_item(fotos_por_ck.get(c["id"], [])), horarios)
        saida.append({
            **c, "respondidas": len(respostas),
            "esperadas": contar_esperadas(itens, respostas, horarios),
            "faltando_foto": sem_foto,
            "lista_faltando": listar_faltando(itens, respostas, horarios),
            # incompleto = falta resposta OU falta foto obrigatória
            "faltando": sem_resposta + sem_foto,
        })
    return saida


def respostas_nao_periodo(inicio: date, fim: date) -> list:
    """Respostas "Não" de checklists CONCLUÍDOS no período (regra do
    sistema: o que não foi finalizado não conta nem aparece)."""
    return _todas_as_linhas(lambda: (
        supabase.table("checklist_respostas")
        .select(
            "id, checklist_template_itens(pergunta), "
            "checklists!inner(template_id, data, status, colaborador_id, supervisor_id, checklist_templates(area, codigo))"
        )
        .eq("resposta", "Não")
        .eq("checklists.status", "completo")
        .gte("checklists.data", inicio.isoformat())
        .lte("checklists.data", fim.isoformat())
        .order("id")
    ))


def justificativas_periodo(inicio: date, fim: date) -> list:
    """Rondas com atraso justificado, em checklists concluídos do período."""
    return _todas_as_linhas(lambda: (
        supabase.table("checklist_justificativas_atraso")
        .select("id, checklists!inner(template_id, data, status, checklist_templates(area, codigo))")
        .eq("checklists.status", "completo")
        .gte("checklists.data", inicio.isoformat())
        .lte("checklists.data", fim.isoformat())
        .order("id")
    ))


def horarios_do_turno(turno_id: int) -> list:
    """Horários (rondas) de todos os checklists naquele turno."""
    return _todas_as_linhas(lambda: (
        supabase.table("checklist_template_horarios")
        .select("id, template_id, horario")
        .eq("turno_id", turno_id)
        .order("id")
    ))


def rondas_com_resposta(checklist_ids: list) -> set:
    """{(checklist_id, horario_id)} que já têm ao menos uma resposta."""
    if not checklist_ids:
        return set()
    linhas = _todas_as_linhas(lambda: (
        supabase.table("checklist_respostas")
        .select("id, checklist_id, horario_id")
        .in_("checklist_id", list(checklist_ids))
        .order("id")
    ))
    return {(l["checklist_id"], l["horario_id"]) for l in linhas}


def checklists_do_dia(data_ref: date):
    res = (
        supabase.table("checklists")
        .select("*, checklist_templates(titulo, area, codigo, tipo_area), turnos(nome)")
        .eq("data", data_ref.isoformat())
        .execute()
    )
    return res.data


def obter_checklist_completo(checklist_id: str, com_bytes: bool = True) -> dict | None:
    """Monta o pacote inteiro de um checklist (dados + itens + horários +
    respostas + nomes de quem preencheu/assinou) pronto pra exportação
    em PDF — evita a página de relatório ter que orquestrar 6 chamadas
    separadas."""
    checklist = buscar_checklist(checklist_id)
    if not checklist:
        return None

    res_template = (
        supabase.table("checklist_templates")
        .select("titulo, area, codigo, id")
        .eq("id", checklist["template_id"])
        .limit(1)
        .execute()
    )
    template = res_template.data[0] if res_template.data else {}

    res_turno = supabase.table("turnos").select("nome").eq("id", checklist["turno_id"]).limit(1).execute()
    turno_nome = res_turno.data[0]["nome"] if res_turno.data else "-"

    itens = listar_itens(checklist["template_id"], incluir_inativos=True)      # histórico mostra também as removidas
    horarios = listar_horarios(checklist["template_id"], checklist["turno_id"])
    respostas = listar_respostas(checklist_id)
    justificativas_atraso = listar_justificativas_atraso(checklist_id)
    pessoas = dados_usuarios((checklist.get("colaborador_id"), checklist.get("supervisor_id")))
    nomes = {i: p["nome"] for i, p in pessoas.items()}

    return {
        "checklist": checklist,
        "template": template,
        "turno_nome": turno_nome,
        "itens": itens,
        "horarios": horarios,
        "respostas": respostas,
        "justificativas_atraso": justificativas_atraso,
        # com_bytes=True baixa as fotos INTEIRAS (só o PDF precisa); as telas usam miniatura.
        "fotos": carregar_bytes(listar_fotos(checklist_id)) if com_bytes else listar_fotos(checklist_id),
        "colaborador_turma": (pessoas.get(checklist.get("colaborador_id")) or {}).get("turma"),
        "supervisor_turma": (pessoas.get(checklist.get("supervisor_id")) or {}).get("turma"),
        "colaborador_nome": nomes.get(checklist.get("colaborador_id"), "-"),
        "supervisor_nome": nomes.get(checklist.get("supervisor_id"), "-"),
    }


def respostas_por_data(data_ref: date):
    # Um dia tem milhares de respostas (15 checklists x 3 turnos x itens x
    # rondas) — precisa paginar, senão o Dashboard conta só as primeiras 1000.
    return _todas_as_linhas(lambda: (
        supabase.table("checklist_respostas")
        .select(
            "checklist_id, resposta, checklist_template_itens(pergunta, criticidade), "
            "checklists!inner(id, data, checklist_templates(titulo, area))"
        )
        .eq("checklists.data", data_ref.isoformat())
        .order("id")
    ))


# =====================================================================
# Usuários
# =====================================================================
def listar_usuarios():
    try:
        return (
            supabase.table("usuarios")
            .select("id,nome,email,matricula,papel,ativo,senha_temporaria,turma")
            .order("nome")
            .execute()
            .data
        )
    except Exception:
        # coluna "turma" ainda não existe (migration não rodada): lista sem ela
        return (
            supabase.table("usuarios")
            .select("id,nome,email,matricula,papel,ativo,senha_temporaria")
            .order("nome")
            .execute()
            .data
        )


def dados_usuarios(ids) -> dict:
    """{id: {"nome": ..., "turma": ...}} — a turma é a FIXA do cadastro."""
    ids_validos = [i for i in ids if i]
    if not ids_validos:
        return {}
    try:
        res = supabase.table("usuarios").select("id, nome, turma").in_("id", ids_validos).execute()
        return {u["id"]: {"nome": u["nome"], "turma": u.get("turma")} for u in res.data}
    except Exception:
        res = supabase.table("usuarios").select("id, nome").in_("id", ids_validos).execute()
        return {u["id"]: {"nome": u["nome"], "turma": None} for u in res.data}


def nomes_usuarios(ids: tuple):
    ids_validos = [i for i in ids if i]
    if not ids_validos:
        return {}
    res = supabase.table("usuarios").select("id, nome").in_("id", ids_validos).execute()
    return {u["id"]: u["nome"] for u in res.data}


# =====================================================================
# Sugestões de novos itens — qualquer usuário sugere, master aprova/rejeita
# =====================================================================
def criar_sugestao(template_id: str, usuario_id: str, pergunta: str, justificativa: str, criticidade: str):
    return supabase.table("checklist_sugestoes").insert({
        "template_id": template_id,
        "sugerido_por": usuario_id,
        "pergunta_sugerida": pergunta.strip(),
        "justificativa": justificativa.strip(),
        "criticidade_sugerida": criticidade,
    }).execute()


def listar_sugestoes(status: str | None = None):
    q = (
        supabase.table("checklist_sugestoes")
        .select("*, checklist_templates(titulo, area), usuarios!checklist_sugestoes_sugerido_por_fkey(nome)")
        .order("criado_em", desc=True)
    )
    if status:
        q = q.eq("status", status)
    return q.execute().data


def aprovar_sugestao(sugestao_id: str, template_id: str, master_id: str, pergunta: str, criticidade: str):
    itens_atuais = listar_itens(template_id, incluir_inativos=True)
    proxima_ordem = max((i["ordem"] for i in itens_atuais), default=0) + 1
    novo_item = supabase.table("checklist_template_itens").insert({
        "template_id": template_id,
        "ordem": proxima_ordem,
        "pergunta": pergunta,
        "criticidade": criticidade,
    }).execute().data[0]

    supabase.table("checklist_sugestoes").update({
        "status": "aprovada",
        "analisado_por": master_id,
        "analisado_em": "now()",
        "item_id": novo_item["id"],
    }).eq("id", sugestao_id).execute()
    return novo_item


def rejeitar_sugestao(sugestao_id: str, master_id: str, motivo: str):
    supabase.table("checklist_sugestoes").update({
        "status": "rejeitada",
        "analisado_por": master_id,
        "analisado_em": "now()",
        "motivo_rejeicao": motivo.strip(),
    }).eq("id", sugestao_id).execute()


# =====================================================================
# Análise 5 Porquês (RCA) — "Formulário 5 Porquês – Parada de Linha"
# =====================================================================
JANELA_MINUTOS_MIN = 30
JANELA_MINUTOS_MAX = 90  # 1h30min — regra impressa no formulário


def respostas_nao_criticas_sem_analise(dias: int = 30):
    """Respostas 'Não' em itens críticos, nos últimos N dias, sem RCA aberta ainda.

    Usada só como atalho opcional (pré-preencher a partir de um checklist);
    o formulário também pode ser aberto avulso, sem essa origem.
    """
    from datetime import date, timedelta
    desde = (date.today() - timedelta(days=dias)).isoformat()

    respostas = (
        supabase.table("checklist_respostas")
        .select(
            "id, resposta, respondido_em, "
            "checklist_template_itens!inner(pergunta, criticidade), "
            "checklists!inner(id, data, template_id, checklist_templates(titulo, area))"
        )
        .eq("resposta", "Não")
        .eq("checklist_template_itens.criticidade", "critica")
        .gte("checklists.data", desde)
        .execute()
    )
    ja_analisadas = {
        a["checklist_resposta_id"]
        for a in supabase.table("analises_5_porques").select("checklist_resposta_id").execute().data
        if a["checklist_resposta_id"]
    }
    return [r for r in respostas.data if r["id"] not in ja_analisadas]


def criar_analise_5_porques(dados: dict, criado_por_id: str) -> dict:
    """dados: data_parada, equipamento, setor, responsavel_id, tempo_parada_minutos,
    descricao_problema, problema, porque_1..5, causa_raiz, e opcionalmente
    checklist_resposta_id/template_id se originada de um checklist."""
    payload = {**dados, "criado_por": criado_por_id}
    return supabase.table("analises_5_porques").insert(payload).execute().data[0]


def listar_analises_5_porques(status: str | None = None):
    q = (
        supabase.table("analises_5_porques")
        .select("*, responsavel:usuarios!analises_5_porques_responsavel_id_fkey(nome, papel)")
        .order("data_parada", desc=True)
    )
    if status:
        q = q.eq("status", status)
    return q.execute().data


def buscar_analise_5_porques(analise_id: str) -> dict | None:
    res = (
        supabase.table("analises_5_porques")
        .select("*, responsavel:usuarios!analises_5_porques_responsavel_id_fkey(nome, papel)")
        .eq("id", analise_id)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def atualizar_analise_5_porques(analise_id: str, campos: dict):
    supabase.table("analises_5_porques").update(campos).eq("id", analise_id).execute()


def registrar_verificacao_eficacia(analise_id: str, eficaz: bool, evidencias: str, verificado_por_id: str):
    supabase.table("analises_5_porques").update({
        "eficaz": eficaz,
        "evidencias": evidencias.strip(),
        "verificado_por": verificado_por_id,
        "verificado_em": "now()",
        "status": "concluida" if eficaz else "em_andamento",
    }).eq("id", analise_id).execute()


# ---------------------------------------------------------------------
# Plano de Ação (tabela "Ação Corretiva | Responsável | Prazo", N linhas)
# ---------------------------------------------------------------------
def listar_acoes_5_porques(analise_id: str):
    return (
        supabase.table("analise_5_porques_acoes")
        .select("*")
        .eq("analise_id", analise_id)
        .order("ordem")
        .execute()
        .data
    )


def adicionar_acao_5_porques(analise_id: str, acao_corretiva: str, responsavel: str, prazo: str | None):
    atuais = listar_acoes_5_porques(analise_id)
    proxima_ordem = max((a["ordem"] for a in atuais), default=0) + 1
    return supabase.table("analise_5_porques_acoes").insert({
        "analise_id": analise_id,
        "ordem": proxima_ordem,
        "acao_corretiva": acao_corretiva.strip(),
        "responsavel": (responsavel or "").strip(),
        "prazo": prazo,
    }).execute().data[0]


def alternar_conclusao_acao(acao_id: str, concluida: bool):
    supabase.table("analise_5_porques_acoes").update({"concluida": concluida}).eq("id", acao_id).execute()


def remover_acao_5_porques(acao_id: str):
    supabase.table("analise_5_porques_acoes").delete().eq("id", acao_id).execute()


# =====================================================================
# Configurações do sistema — logo da empresa (Supabase Storage)
# =====================================================================
LOGO_BUCKET = "logos"


def obter_configuracoes():
    res = supabase.table("configuracoes_sistema").select("*").eq("id", 1).limit(1).execute()
    return res.data[0] if res.data else None


def atualizar_logo(conteudo: bytes, nome_arquivo: str) -> str:
    extensao = nome_arquivo.rsplit(".", 1)[-1].lower()
    caminho = f"logo.{extensao}"
    content_type = f"image/{'jpeg' if extensao in ('jpg', 'jpeg') else extensao}"
    opcoes = {"content-type": content_type, "upsert": "true"}

    try:
        supabase.storage.from_(LOGO_BUCKET).upload(caminho, conteudo, opcoes)
    except Exception:
        supabase.storage.from_(LOGO_BUCKET).update(caminho, conteudo, opcoes)

    url_publica = supabase.storage.from_(LOGO_BUCKET).get_public_url(caminho)
    supabase.table("configuracoes_sistema").update({
        "logo_path": caminho,
        "logo_url": url_publica,
    }).eq("id", 1).execute()
    return url_publica


def remover_logo():
    config = obter_configuracoes()
    if config and config.get("logo_path"):
        try:
            supabase.storage.from_(LOGO_BUCKET).remove([config["logo_path"]])
        except Exception:
            pass
    supabase.table("configuracoes_sistema").update({
        "logo_path": None,
        "logo_url": None,
    }).eq("id", 1).execute()


def obter_logo_bytes():
    """Usada na geração do cartaz/etiqueta de QR Code (precisa dos bytes, não só da URL)."""
    config = obter_configuracoes()
    if not config or not config.get("logo_path"):
        return None
    try:
        return supabase.storage.from_(LOGO_BUCKET).download(config["logo_path"])
    except Exception:
        return None


# Logo padrão embutida no projeto (assets/), usada só até o master subir
# uma pela Administração pela primeira vez. Depois disso, a do Storage
# sempre tem prioridade — esse arquivo local nunca é sobrescrito.
LOGO_LOCAL_FALLBACK = Path(__file__).resolve().parent.parent / "assets" / "logo_guararapes.png"


def obter_logo_bytes_com_fallback():
    """Para uso em geração de imagem/PDF (qrcode_gen), que precisa de bytes."""
    conteudo = obter_logo_bytes()
    if conteudo:
        return conteudo
    if LOGO_LOCAL_FALLBACK.exists():
        return LOGO_LOCAL_FALLBACK.read_bytes()
    return None


def obter_logo_url_com_fallback():
    """Para uso em st.image() (aceita tanto URL quanto caminho local)."""
    config = obter_configuracoes()
    if config and config.get("logo_url"):
        return config["logo_url"]
    if LOGO_LOCAL_FALLBACK.exists():
        return str(LOGO_LOCAL_FALLBACK)
    return None


# Verde extraído por pixel da logo Guararapes (folha) — é o padrão de
# fábrica. Editável em Administração → Identidade Visual sem redeploy
# (best-effort via CSS, ver src/tema.py); o método garantido pra qualquer
# widget é editar .streamlit/config.toml e fazer redeploy.
COR_PADRAO_GUARARAPES = "#667f38"


def obter_cor_primaria() -> str:
    config = obter_configuracoes()
    if config and config.get("cor_primaria"):
        return config["cor_primaria"]
    return COR_PADRAO_GUARARAPES


def atualizar_cor_primaria(cor_hex: str):
    supabase.table("configuracoes_sistema").update({"cor_primaria": cor_hex}).eq("id", 1).execute()


def restaurar_cor_padrao():
    atualizar_cor_primaria(COR_PADRAO_GUARARAPES)


def obter_autocadastro_requer_aprovacao() -> bool:
    config = obter_configuracoes()
    return bool(config and config.get("autocadastro_requer_aprovacao"))


def atualizar_autocadastro_requer_aprovacao(valor: bool):
    supabase.table("configuracoes_sistema").update({
        "autocadastro_requer_aprovacao": valor,
    }).eq("id", 1).execute()
