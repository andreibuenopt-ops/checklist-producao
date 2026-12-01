from src.guia_uso import SECOES, gerar_pdf_guia


def test_pdf_do_guia_e_gerado_e_tem_todas_as_secoes():
    pdf = gerar_pdf_guia(None)
    assert pdf.startswith(b"%PDF") and len(pdf) > 5000
    assert len(SECOES) >= 10 and all(p for _, _, p in SECOES)
