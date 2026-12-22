"""Legenda opcional da foto: grava junto; se a coluna não existe, salva a foto sem ela."""
import io

import pytest
from PIL import Image


class _Q:
    def __init__(self, sb): self.sb = sb
    def insert(self, linha): self.linha = linha; return self
    def execute(self):
        if "legenda" in self.linha and not self.sb.tem_coluna:
            raise RuntimeError("column legenda does not exist")
        self.sb.gravadas.append(self.linha)
        from types import SimpleNamespace
        return SimpleNamespace(data=[self.linha])


class _SB:
    def __init__(self, tem_coluna): self.tem_coluna, self.gravadas = tem_coluna, []
    def table(self, _): return _Q(self)


def _jpg():
    b = io.BytesIO(); Image.new("RGB", (3000, 2000), (120, 60, 20)).save(b, "JPEG"); return b.getvalue()


@pytest.fixture
def fotos(monkeypatch):
    import src.fotos as f
    monkeypatch.setattr(f, "_subir", lambda caminho, conteudo, registrar: registrar())
    return f


@pytest.mark.parametrize("tem", [True, False])
def test_legenda_grava_ou_cai_para_sem_legenda(fotos, monkeypatch, tem):
    sb = _SB(tem); monkeypatch.setattr(fotos, "supabase", sb)
    fotos.enviar_foto("c", "i", "h", b"x", "u", legenda="  vazamento na válvula  ")
    assert len(sb.gravadas) == 1
    assert ("legenda" in sb.gravadas[0]) is tem
    if tem:
        assert sb.gravadas[0]["legenda"] == "vazamento na válvula"


def test_sem_legenda_nao_manda_a_coluna(fotos, monkeypatch):
    sb = _SB(True); monkeypatch.setattr(fotos, "supabase", sb)
    fotos.enviar_foto("c", "i", "h", b"x", "u")
    assert "legenda" not in sb.gravadas[0]


def test_foto_nova_fica_pequena(fotos):
    out = fotos.comprimir_imagem(_jpg())
    assert len(out) <= 60_000 and max(Image.open(io.BytesIO(out)).size) <= 900


def test_zip_das_fotos_do_checklist(monkeypatch):
    import io
    import zipfile

    import src.fotos as f
    monkeypatch.setattr(f, "baixar_foto", lambda c: b"JPG" + c.encode())
    z = f.zip_fotos([{"item_id": "i1", "caminho": "a"}, {"item_id": "i2", "caminho": "b"}], {"i1": "Pressão da bomba / óleo?", "i2": ""})
    nomes = zipfile.ZipFile(io.BytesIO(z)).namelist()
    assert nomes == ["01_Press_o_da_bomba_leo.jpg", "02_foto.jpg"]


def test_contar_fotos_por_checklist(monkeypatch):
    from types import SimpleNamespace

    import src.fotos as f

    class Q:
        def select(s, *a): return s
        def in_(s, *a): return s
        def limit(s, *a): return s
        def execute(s): return SimpleNamespace(data=[{"checklist_id": "a"}, {"checklist_id": "a"}, {"checklist_id": "b"}])
    monkeypatch.setattr(f, "supabase", SimpleNamespace(table=lambda t: Q()))
    assert f.contar_fotos_por_checklist(["a", "b", "c"]) == {"a": 2, "b": 1}


def test_cabecalho_subtema_so_quando_muda():
    from src.itens import cabecalho_subtema
    a, b, c = {"subtema": "Saída de RUC"}, {"subtema": "Saída de RUC"}, {"subtema": "Produção de RUC"}
    cab, ant = cabecalho_subtema("", a); assert cab == "Saída de RUC"
    cab, ant = cabecalho_subtema(ant, b); assert cab is None
    cab, ant = cabecalho_subtema(ant, {"subtema": ""}, eh_filho=True); assert cab is None and ant == "Saída de RUC"
    cab, ant = cabecalho_subtema(ant, c); assert cab == "Produção de RUC"
    cab, ant = cabecalho_subtema(ant, {}); assert cab is None and ant == ""
