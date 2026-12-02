"""Formulário dedicado do Ecoresinator (cozinha de cola).

Diferente dos demais checklists: não é Sim/Não por pergunta, é uma
leitura técnica (vazão, eficiência, pressão) por bico injetor, feita
uma vez por turno "logo na primeira hora" — sem horário fixo, o
operador registra a hora real que fez a rotina. Por isso vive fora do
motor genérico de checklist_templates/itens/horarios/respostas.
"""
from datetime import date, timedelta

from src.db import supabase
from src.turnos import chave_ordem, turno_e_data_referencia

NUMERO_BICOS = 14

CAMPOS_GLOBAIS_SIMNAO = (
    "rodizio_ligado", "flush_ligado", "valvula_proporcional_auto",
    "agulhas_force_abertura", "bomba_resina_manutencao",
)
CAMPOS_GLOBAIS_NUMERICOS = (
    "pressao_bomba_resina", "pressao_coletor_resina", "pressao_bomba_agua",
    "pressao_coletor_agua", "pressao_vapor_coletor", "vazao_resina_bomba",
)
CAMPOS_GLOBAIS_TEXTO = (
    "bicos_em_manutencao", "bicos_em_producao", "bomba_resina_em_uso", "bomba_parafina_em_uso",
)


def _leituras_vazias() -> list[dict]:
    return [
        {
            "numero": n, "vazao_lmin": None, "eficiencia_pct": None, "abertura_valvula_pct": None,
            "falha_3_vias": "Não", "falha_agulha": "Não", "falha_vazao": "Não",
        }
        for n in range(1, NUMERO_BICOS + 1)
    ]


def obter_ou_criar_ecoresinator(turno_id: int, data_referencia: date) -> dict:
    res = (
        supabase.table("ecoresinator_checklists")
        .select("*")
        .eq("turno_id", turno_id)
        .eq("data", data_referencia.isoformat())
        .limit(1)
        .execute()
    )
    if res.data:
        return res.data[0]
    novo = supabase.table("ecoresinator_checklists").insert({
        "turno_id": turno_id,
        "data": data_referencia.isoformat(),
        "leituras_bicos": _leituras_vazias(),
    }).execute()
    return novo.data[0]


def buscar_ecoresinator(checklist_id: str) -> dict | None:
    res = supabase.table("ecoresinator_checklists").select("*").eq("id", checklist_id).limit(1).execute()
    return res.data[0] if res.data else None


def definir_colaborador_ecoresinator(checklist_id: str, usuario_id: str):
    atual = buscar_ecoresinator(checklist_id)
    if atual and atual.get("colaborador_id"):
        return
    supabase.table("ecoresinator_checklists").update({"colaborador_id": usuario_id}).eq("id", checklist_id).execute()


def salvar_ecoresinator(checklist_id: str, campos: dict):
    """Grava os campos globais + leituras_bicos numa única chamada
    (mesmo princípio de lote usado no checklist genérico)."""
    supabase.table("ecoresinator_checklists").update(campos).eq("id", checklist_id).execute()


def concluir_ecoresinator(checklist_id: str, assinante_id: str, comentario: str):
    supabase.table("ecoresinator_checklists").update({
        "supervisor_id": assinante_id,
        "comentario": comentario,
        "status": "completo",
        "concluido_em": "now()",
    }).eq("id", checklist_id).execute()


def ecoresinator_do_dia(data_ref: date):
    res = (
        supabase.table("ecoresinator_checklists")
        .select("*, turnos(nome)")
        .eq("data", data_ref.isoformat())
        .execute()
    )
    return res.data


def ecoresinator_periodo(inicio: date, fim: date) -> list:
    res = (
        supabase.table("ecoresinator_checklists")
        .select("id, turno_id, data, status")
        .gte("data", inicio.isoformat())
        .lte("data", fim.isoformat())
        .execute()
    )
    return res.data


def ecoresinator_primeiro_dia() -> date | None:
    """Dia do registro mais antigo — usado como 'data de início' do
    Ecoresinator no índice de aderência (ele não é um template)."""
    res = supabase.table("ecoresinator_checklists").select("data").order("data").limit(1).execute()
    return date.fromisoformat(str(res.data[0]["data"])[:10]) if res.data else None


def ecoresinator_historico(inicio: date, fim: date) -> list:
    """Registros completos (com leituras) do período, do mais recente ao mais antigo."""
    res = (
        supabase.table("ecoresinator_checklists")
        .select("*")
        .gte("data", inicio.isoformat())
        .lte("data", fim.isoformat())
        .order("data", desc=True)
        .limit(1000)
        .execute()
    )
    return res.data


def tem_leituras_digitadas(checklist: dict) -> bool:
    """True se alguma leitura/parâmetro foi digitado e salvo (alternativa à foto)."""
    if any(
        l.get(c) not in (None, "") for l in (checklist.get("leituras_bicos") or [])
        for c in ("vazao_lmin", "eficiencia_pct", "abertura_valvula_pct")
    ):
        return True
    return any(
        checklist.get(c) not in (None, "", 0, 0.0)
        for c in (*CAMPOS_GLOBAIS_SIMNAO, *CAMPOS_GLOBAIS_NUMERICOS, *CAMPOS_GLOBAIS_TEXTO)
    )


def listar_pendentes_ecoresinator(colaborador_id: str | None = None, dias: int = 30) -> list:
    """Rotinas ainda sem assinatura (status != completo), inclusive a do turno em andamento
    (dá para assinar assim que o registro existe). Cada linha traz `vazio=True` quando não
    tem foto nem leitura digitada — essas NÃO podem ser assinadas (seria assinar em branco)."""
    atual = turno_e_data_referencia()
    q = (
        supabase.table("ecoresinator_checklists").select("*").neq("status", "completo")
        .gte("data", (atual.data_referencia - timedelta(days=dias)).isoformat())
    )
    if colaborador_id:
        q = q.eq("colaborador_id", colaborador_id)
    chave_atual = chave_ordem(atual.turno_id, atual.data_referencia)
    linhas = q.order("data", desc=True).limit(500).execute().data
    com_foto: set = set()
    ids = [r["id"] for r in linhas]
    try:
        for i in range(0, len(ids), 40):
            for f in supabase.table("ecoresinator_fotos").select("ecoresinator_id").in_("ecoresinator_id", ids[i:i + 40]).execute().data:
                com_foto.add(f["ecoresinator_id"])
    except Exception:          # tabela de fotos ainda não criada
        pass
    saida = []
    for r in linhas:
        chave = chave_ordem(r["turno_id"], date.fromisoformat(str(r["data"])[:10]))
        if chave > chave_atual:
            continue
        saida.append({**r, "vazio": not (r["id"] in com_foto or tem_leituras_digitadas(r)),
                      "turno_atual": chave == chave_atual})
    return saida
