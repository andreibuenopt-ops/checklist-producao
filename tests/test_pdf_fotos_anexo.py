"""PDFs com muitas fotos por pergunta: as 3 primeiras ficam abaixo da pergunta, o resto vai
para o 'Anexo fotográfico' no fim — e a geração nunca pode quebrar por causa da quantidade."""
import io

import pytest
from PIL import Image


def _foto(i, legenda="Legenda longa " * 25):
    b = io.BytesIO()
    Image.new("RGB", (1280, 960), ((i * 23) % 255, 90, 160)).save(b, "JPEG")
    return {"bytes": b.getvalue(), "legenda": legenda}


def _texto_pdf(pdf: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)


def _dados_checklist(n_fotos, itens=1):
    its = [{"id": f"i{k}", "pergunta": f"Pergunta {k}", "tipo_resposta": "sim_nao"} for k in range(itens)]
    return {
        "checklist": {"id": "c", "data": "2026-12-30", "status": "completo", "comentario": ""},
        "template": {"nome": "T", "codigo": "X"}, "turno_nome": "A",
        "itens": its, "horarios": [{"id": "h1", "horario": "06:00:00"}],
        "respostas": {(i["id"], "h1"): {"resposta": "Sim", "observacao": ""} for i in its},
        "fotos": [dict(_foto(k), item_id=i["id"], horario_id="h1") for i in its for k in range(n_fotos)],
    }


@pytest.mark.parametrize("n", [0, 3, 4, 10, 25])
def test_pdf_checklist_nao_quebra_com_muitas_fotos(n):
    from src.pdf_checklist import gerar_pdf_checklist
    pdf = gerar_pdf_checklist(_dados_checklist(n))
    assert pdf.startswith(b"%PDF")
    texto = _texto_pdf(pdf)
    if n > 3:
        assert "Anexo fotográfico" in texto
        assert (f"fotos 4 a {n}" in texto) if n > 4 else ("foto 4" in texto)
        assert f"+{n - 3} foto" in texto                      # aviso embaixo da pergunta
    else:
        assert "Anexo fotográfico" not in texto


def test_pdf_checklist_varias_perguntas_com_muitas_fotos():
    from src.pdf_checklist import gerar_pdf_checklist
    pdf = gerar_pdf_checklist(_dados_checklist(7, itens=4))
    texto = _texto_pdf(pdf)
    assert texto.count("fotos 4 a 7") == 4
    assert "Pergunta 3" in texto


@pytest.mark.parametrize("n", [3, 5, 10])
def test_pdf_parada_nao_quebra_com_muitas_fotos(n):
    from src.pdf_parada import gerar_pdf_parada
    dados = {
        "parada": {"status": "completo", "data": "2026-12-30", "descricao": "", "comentario": ""},
        "tipo_nome": "Prensa", "turno_nome": "A", "colaborador_nome": "X", "supervisor_nome": "Y",
        "itens": [{"id": "p1", "pergunta": "Pergunta parada"}],
        "respostas": {"p1": {"resposta": "Sim", "observacao": ""}},
        "fotos": [dict(_foto(k), item_id="p1") for k in range(n)],
    }
    pdf = gerar_pdf_parada(dados)
    assert pdf.startswith(b"%PDF")
    if n > 3:
        assert "Anexo fotográfico" in _texto_pdf(pdf)
