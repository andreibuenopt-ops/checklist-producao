"""Utilitário compartilhado pelos geradores de PDF (pdf_checklist.py,
pdf_dashboard.py): remove emoji/símbolos que a fonte padrão do reportlab
(Helvetica/WinAnsi) não sabe desenhar — apareceriam como quadrado preto
sólido em vez do caractere. Mantém letras acentuadas (ã, ç, é etc.), que
essa fonte já suporta bem — não é um problema de português, é só emoji.
"""
import re

_PADRAO_EMOJI = re.compile(
    "["
    "\U0001F300-\U0001FAFF"  # emojis diversos (símbolos, pictogramas, rostos...)
    "\U00002600-\U000027BF"  # símbolos diversos e dingbats (☀✅❌➖✍️ etc.)
    "\U0001F000-\U0001F0FF"
    "\U0001F900-\U0001F9FF"
    "\uFE0F"                  # variation selector (deixa o emoji "colorido")
    "]+",
    flags=re.UNICODE,
)


def texto_seguro(texto) -> str:
    """Remove emoji e comprime espaços duplicados que sobram da remoção."""
    if not texto:
        return texto
    limpo = _PADRAO_EMOJI.sub("", str(texto))
    return re.sub(r"[ \t]+", " ", limpo).strip()


def grade_fotos(fotos: list[dict], estilo_texto, largura_total, colunas: int = 2):
    """Fotos de UMA pergunta em grade (2 por linha, moldura cinza, legenda embaixo) — para ficar
    logo abaixo da pergunta no PDF. `fotos`: dicts com `bytes` e, opcional, `legenda`. None se não houver."""
    import io

    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as RLImage
    from reportlab.platypus import Paragraph, Table, TableStyle

    larg = (largura_total - 4 * mm) / colunas
    celulas = []
    for f in fotos:
        if not f.get("bytes"):
            continue
        try:
            img = RLImage(io.BytesIO(f["bytes"]))
            esc = min((larg - 6 * mm) / img.imageWidth, 62 * mm / img.imageHeight, 1.0)
            img.drawWidth, img.drawHeight = img.imageWidth * esc, img.imageHeight * esc
        except Exception:
            continue
        partes = [[img]]
        if f.get("legenda"):
            partes.append([Paragraph(f"<i>{texto_seguro(f['legenda'])[:300]}</i>", estilo_texto)])
        mini = Table(partes, colWidths=[larg - 2 * mm])
        mini.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#EEEEEE")),
            ("BOX", (0, 0), (0, 0), 0.5, colors.HexColor("#BBBBBB")),
            ("ALIGN", (0, 0), (0, 0), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        celulas.append(mini)
    if not celulas:
        return None
    linhas = [celulas[i:i + colunas] + [""] * (colunas - len(celulas[i:i + colunas])) for i in range(0, len(celulas), colunas)]
    t = Table(linhas, colWidths=[larg] * colunas)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 1),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t
