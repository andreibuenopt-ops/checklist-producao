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


FOTOS_NA_PERGUNTA = 3   # quantas fotos ficam logo abaixo da pergunta; as demais vão para o anexo do fim


def grade_fotos(fotos: list[dict], estilo_texto, largura_total, colunas: int = 2, limite: int | None = FOTOS_NA_PERGUNTA):
    """Fotos de UMA pergunta em grade (2 por linha, moldura cinza, legenda embaixo) — para ficar
    logo abaixo da pergunta no PDF. `fotos`: dicts com `bytes` e, opcional, `legenda`. None se não houver.

    Só as `limite` primeiras entram aqui: a grade vive dentro de UMA linha de tabela, que não quebra de
    página — com fotos demais ela passa da altura da folha e o reportlab dá LayoutError. O que passar do
    limite vai para `anexo_fotos` (no fim do PDF) e esta grade ganha o aviso "+N foto(s) no anexo"."""
    import io

    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as RLImage
    from reportlab.platypus import Paragraph, Table, TableStyle

    larg = (largura_total - 4 * mm) / colunas
    celulas = []
    validas = [f for f in fotos if f.get("bytes")]
    extras = len(validas) - limite if limite is not None and len(validas) > limite else 0
    for f in (validas[:limite] if limite is not None else validas):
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
    estilo = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 1),
              ("RIGHTPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if extras:
        linhas.append([Paragraph(f"<b>+{extras} foto(s) desta pergunta no Anexo fotográfico, no fim do documento.</b>",
                                 estilo_texto)] + [""] * (colunas - 1))
        estilo.append(("SPAN", (0, len(linhas) - 1), (-1, len(linhas) - 1)))
    t = Table(linhas, colWidths=[larg] * colunas)
    t.setStyle(TableStyle(estilo))
    return t


def anexo_fotos(grupos: list[tuple[str, list[dict]]], estilo_texto, estilo_titulo, largura_total, ja_mostradas: int = FOTOS_NA_PERGUNTA):
    """Seção "Anexo fotográfico" para o fim do PDF. `grupos`: [(rótulo da pergunta, TODAS as fotos dela)].
    Mostra só as que passaram do limite da pergunta (a partir da foto `ja_mostradas`+1), cada pergunta com
    seu rótulo e numeração ("fotos 4 a 7"). Cada linha de fotos é uma tabela própria, então quebra de
    página normalmente, qualquer que seja a quantidade. Lista vazia se não há o que anexar."""
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, PageBreak, Paragraph, Spacer

    blocos = []
    for rotulo, fotos in grupos:
        validas = [f for f in fotos if f.get("bytes")]
        resto = validas[ja_mostradas:]
        if not resto:
            continue
        titulo = (f"<b>{texto_seguro(rotulo)}</b> — "
                  + (f"foto {ja_mostradas + 1}" if len(resto) == 1 else f"fotos {ja_mostradas + 1} a {len(validas)}"))
        grade = None
        for i in range(0, len(resto), 2):                       # uma tabelinha por linha de 2 fotos: quebra entre linhas
            linha = grade_fotos(resto[i:i + 2], estilo_texto, largura_total, limite=None)
            if linha is None:
                continue
            blocos.append(KeepTogether([Paragraph(titulo, estilo_texto), linha]) if grade is None else linha)
            grade = linha
        blocos.append(Spacer(1, 3 * mm))
    if not blocos:
        return []
    return [PageBreak(), Paragraph("Anexo fotográfico", estilo_titulo), Spacer(1, 2 * mm)] + blocos
