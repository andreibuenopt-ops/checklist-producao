"""Ecoresinator só com foto: concluir exige 1 foto OU leituras digitadas."""
import pytest


@pytest.fixture
def ui():
    import src.ecoresinator_ui as m
    return m


def _vazio():
    return {"leituras_bicos": [{"numero": 1, "vazao_lmin": None, "eficiencia_pct": None, "abertura_valvula_pct": None}],
            "rodizio_ligado": None, "pressao_bomba_resina": None, "bicos_em_manutencao": ""}


def test_sem_nada_digitado_nao_conta(ui):
    assert ui.tem_leituras_digitadas(_vazio()) is False


def test_zero_padrao_do_number_input_nao_conta(ui):
    c = _vazio(); c["pressao_bomba_resina"] = 0.0
    assert ui.tem_leituras_digitadas(c) is False


def test_bico_preenchido_conta(ui):
    c = _vazio(); c["leituras_bicos"][0]["vazao_lmin"] = 12.5
    assert ui.tem_leituras_digitadas(c) is True


def test_parametro_preenchido_conta(ui):
    c = _vazio(); c["rodizio_ligado"] = "Sim"
    assert ui.tem_leituras_digitadas(c) is True


def test_pendentes_so_turno_encerrado_e_com_registro(monkeypatch):
    from datetime import date, timedelta
    from types import SimpleNamespace

    import src.ecoresinator as eco
    from src.turnos import turno_e_data_referencia

    atual = turno_e_data_referencia()
    ontem = (atual.data_referencia - timedelta(days=2)).isoformat()
    linhas = [
        {"id": "com_foto", "turno_id": 1, "data": ontem, "leituras_bicos": []},
        {"id": "vazia", "turno_id": 1, "data": ontem, "leituras_bicos": []},
        {"id": "digitada", "turno_id": 2, "data": ontem, "leituras_bicos": [], "rodizio_ligado": "Sim"},
        {"id": "turno_atual", "turno_id": atual.turno_id, "data": atual.data_referencia.isoformat(), "rodizio_ligado": "Sim", "leituras_bicos": []},
    ]

    class Q:
        def __init__(s, t): s.t = t
        def select(s, *a): return s
        def neq(s, *a): return s
        def eq(s, *a): return s
        def gte(s, *a): return s
        def order(s, *a, **k): return s
        def limit(s, *a): return s
        def in_(s, *a): return s
        def execute(s): return SimpleNamespace(data=linhas if s.t == "ecoresinator_checklists" else [{"ecoresinator_id": "com_foto"}])

    monkeypatch.setattr(eco, "supabase", SimpleNamespace(table=lambda t: Q(t)))
    ids = {r["id"] for r in eco.listar_pendentes_ecoresinator()}
    assert ids == {"com_foto", "digitada"}
