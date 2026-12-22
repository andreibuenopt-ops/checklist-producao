"""Passo a passo do aplicativo — conteúdo único usado na página "📖 Como usar" e no PDF.

Para atualizar o guia, edite só SECOES abaixo (título, texto de abertura e passos)."""
import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer

from src.pdf_utils import texto_seguro

TITULO = "Checklist Diário Rotineiro — Passo a passo"
SUBTITULO = "Guararapes · Fábrica de MDF"

# (título, abertura, [passos])
SECOES = [
    ("1. Como o sistema funciona",
     "Cada área de produção tem um checklist digital. Você responde durante o turno, o sistema guarda tudo "
     "(com data, hora e quem respondeu) e o histórico nunca se perde.",
     ["**Turnos:** A Manhã 05:20–13:40 · B Tarde 13:40–22:00 · C Noite 22:00–05:20. "
      "O turno C conta no dia de produção **seguinte** (o que começa às 22:00 de segunda é de terça).",
      "**Rondas:** o checklist tem horários programados dentro do turno. Cada horário é uma ronda a responder.",
      "**Atrasos:** respondeu mais de 60 min depois do horário? O sistema pede uma justificativa de atraso.",
      "**Nada é apagado:** checklists assinados não mudam, e perguntas removidas ficam guardadas no histórico."]),

    ("2. Primeiro acesso",
     "Só na primeira vez.",
     ["Abra o link do aplicativo (ou escaneie o QR Code da sua área).",
      "Toque em **Criar minha conta** e preencha: nome completo, e-mail da empresa, número do crachá (matrícula) e uma senha.",
      "A conta fica **pendente** até um administrador liberar. Avise seu supervisor.",
      "Depois de liberada, entre com **e-mail ou matrícula** + senha e toque em **Entrar**.",
      "Na barra lateral, em **Minha turma**, escolha sua turma (A/B/C/D). Ela aparece no histórico e nos relatórios."]),

    ("3. Preencher o checklist (operador)",
     "O fluxo principal do dia a dia.",
     ["Escaneie o **QR Code** fixo da área, ou abra **📋 Preencher Checklist** no menu lateral e escolha a área.",
      "Confirme o **turno** e a **data de referência** mostrados no topo.",
      "Para cada pergunta marque **Sim**, **Não** ou **N/A**. Se marcar **Não**, descreva o problema na observação.",
      "Algumas perguntas têm **sub-perguntas**: elas só aparecem quando a pergunta principal for **Sim** "
      "(ex.: “Houve parada programada?”).",
      "Perguntas de texto livre pedem uma descrição escrita.",
      "**Fotos:** toque em **📷 Tirar foto** (abre a câmera direto; a foto volta sozinha, sem passar pela galeria) ou **🖼️ Galeria**. Até 10 por pergunta. "
      "Em perguntas com **foto obrigatória** o checklist não fecha sem ela. "
      "Use “📝 Explicar a foto” (opcional) para dizer o que aparece nela.",
      "Toque em **💾 Atualizar respostas** para gravar. Dá para voltar depois e completar o que faltou, "
      "inclusive anexar a foto depois, enquanto o checklist estiver aberto.",
      "Se estiver atrasado em relação ao horário da ronda, escreva a **justificativa** pedida."]),

    ("4. Concluir e assinar",
     "O checklist só vale como feito depois de concluído.",
     ["Confira se todas as perguntas foram respondidas e as fotos obrigatórias anexadas.",
      "Toque em **💾 Atualizar respostas** uma última vez.",
      "Toque em **✅ Concluir checklist**. Você assina com o seu próprio login.",
      "⚠️ Depois de concluído, **não dá mais para editar**.",
      "Opcional: **Assinar com outro usuário** (supervisor, coordenação ou administrador) para dupla checagem.",
      "O comentário final é opcional — use para explicar o que foi resolvido ou ficou pendente."]),

    ("5. Esqueci de assinar",
     "Acontece. Não perde o que foi preenchido.",
     ["Abra **📜 Histórico** → aba **✍️ Pendentes de assinatura**.",
      "Aparecem os checklists de turnos que já acabaram, com respostas, e ainda sem assinatura. "
      "Quem é de produção vê só os que ele mesmo preencheu.",
      "Selecione, revise e toque em **✅ Assinar e concluir**. Ele conta no **dia em que foi feito**, não no da assinatura.",
      "Se faltarem respostas, o checklist é assinado como **incompleto** (fica marcado).",
      "Checklist aberto sem nenhuma resposta não aparece (não há o que assinar): aparece só no Histórico como “sem assinatura”."]),

    ("6. Ecoresinator (cozinha de cola)",
     "Rotina própria, uma vez por turno, logo na primeira hora.",
     ["Abra **🧪 Ecoresinator** (ou o QR Code fixo dele).",
      "**Fotografe o painel/leituras** (até 8 fotos) e informe a **hora real** em que fez a inspeção.",
      "Digitar leituras por bico e parâmetros é **opcional** (“⌨️ Digitar leituras”).",
      "Para concluir é preciso **pelo menos 1 foto** ou leituras digitadas e salvas.",
      "Concluir assina com o seu login. Se esquecer, a rotina aparece em **Histórico → Pendentes de assinatura → 🧪 Ecoresinator**.",
      "O acompanhamento (grade dia × turno, PDF, evolução dos parâmetros) fica em **Histórico → 🧪 Ecoresinator**."]),

    ("7. Parada de linha",
     "Quando a linha parar, registre.",
     ["No checklist, responda **Sim** em “Houve parada?” ou abra **🛑 Parada de Linha** no menu.",
      "Escolha o **tipo**: programada, saída de finos ou corretiva.",
      "Preencha o checklist específico daquele tipo, com **fotos por pergunta (até 10)**.",
      "Toque em **✅ Concluir checklist de parada**. Pode haver várias paradas no mesmo turno — cada uma abre um checklist novo."]),

    ("8. Área externa sem internet (Modo offline)",
     "Para áreas sem sinal.",
     ["**Com internet**, abra **📴 Modo offline**. O celular se atualiza sozinho com os checklists dos próximos **14 dias** "
      "(não precisa preparar a cada turno).",
      "No menu do navegador, escolha **Adicionar à tela inicial** para abrir como aplicativo.",
      "Na área, abra a **tela offline** e preencha normalmente: Sim/Não/N-A, observação, fotos e justificativa de atraso.",
      "Quando voltar o sinal, abra **📴 Modo offline** de novo: o envio é **automático**.",
      "Não deu certo ou apareceu erro? A página mostra o motivo de cada item. O que está no celular **não se perde** até enviar.",
      "Assinar o checklist é feito depois, com internet (Histórico → Pendentes)."]),

    ("9. Acompanhamento (supervisão e gestão)",
     "Telas de consulta e controle.",
     ["**📜 Histórico:** todos os checklists por área, período, turno e turma (📷 marca os que têm fotos; filtro “Só os que têm fotos”). "
      "Ao abrir um checklist: **📷 Fotos deste checklist** (tamanho grande ou ZIP com todas), **📄 Baixar PDF (com fotos)** em um clique "
      "e **✉️ Abrir e-mail** (baixe o PDF e anexe — o navegador não anexa sozinho).",
      "**📊 Dashboard** (supervisor e acima): resultados do dia ou de qualquer dia passado, itens críticos e PDF.",
      "**📈 Aderência** (supervisor e acima): quais checklists mais ficam sem fazer e relatório mensal de realização.",
      "**👥 Equipes:** o filtro de equipe mostra só o que foi feito ou assinado por pessoas daquela equipe.",
      "**🖨️ Gerar QR Codes** (supervisor e acima): imprime o QR fixo de cada área.",
      "**🔍 5 Porquês** (coordenação e acima): análise de causa raiz de paradas."]),

    ("10. Sugestões de melhoria",
     "Viu uma pergunta que falta ou está errada? Diga.",
     ["Abra **💡 Sugestões**, escreva a pergunta sugerida e envie.",
      "O administrador analisa; se aprovar, ela entra no checklist."]),

    ("11. Administração (administrador / master)",
     "Configuração do sistema.",
     ["**Usuários:** aprovar contas novas, definir papel (produção, supervisor, coordenação, administrador, master) e turma.",
      "**Checklists:** criar áreas, definir horários por turno e as perguntas (criticidade, tipo de resposta, foto obrigatória, sub-perguntas e **sub-tema**, que agrupa perguntas sob um título).",
      "**Remover pergunta:** um clique. Se ela já tem histórico, é só desativada (some dos novos checklists, o passado fica intacto) "
      "e pode ser restaurada em “🗃️ Perguntas removidas”.",
      "**Equipes:** cadastro de equipes e membros com datas.",
      "**Armazenamento:** acompanha o espaço usado pelas fotos e apaga fotos antigas."]),

    ("12. Dúvidas frequentes",
     "",
     ["**Não consigo entrar:** sua conta pode estar pendente. Fale com o administrador.",
      "**Errei uma resposta:** corrija e toque em Atualizar respostas, desde que o checklist ainda não tenha sido concluído.",
      "**Errei depois de concluir:** não dá para editar. Avise o supervisor e descreva o ocorrido em um novo registro/observação.",
      "**A foto não envia:** a internet pode estar fraca. Tente de novo; na área sem sinal use o Modo offline.",
      "**Meu checklist não aparece na lista de Pendentes:** pode não ter nenhuma resposta (veja o passo 5) ou o turno ainda não acabou."]),
]


def _limpa(txt: str) -> str:
    """Markdown simples → marcação do reportlab, com texto escapado."""
    partes = texto_seguro(txt).split("**")
    return "".join(f"<b>{p}</b>" if i % 2 else p for i, p in enumerate(partes))


def gerar_pdf_guia(logo_bytes: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm, title=TITULO)
    base = getSampleStyleSheet()
    titulo = ParagraphStyle("t", parent=base["Title"], fontSize=20, spaceAfter=2, textColor=colors.HexColor("#1f3a5f"))
    sub = ParagraphStyle("s", parent=base["Normal"], fontSize=10, textColor=colors.grey, alignment=1, spaceAfter=10)
    h = ParagraphStyle("h", parent=base["Heading2"], fontSize=13, textColor=colors.HexColor("#1f3a5f"), spaceBefore=10, spaceAfter=3)
    txt = ParagraphStyle("p", parent=base["Normal"], fontSize=10, leading=14)
    passo = ParagraphStyle("li", parent=txt, leftIndent=14, bulletIndent=2, spaceAfter=2)

    el = []
    if logo_bytes:
        try:
            img = RLImage(io.BytesIO(logo_bytes))
            esc = min(45 * mm / img.imageWidth, 18 * mm / img.imageHeight, 1.0)
            img.drawWidth, img.drawHeight = img.imageWidth * esc, img.imageHeight * esc
            img.hAlign = "CENTER"
            el += [img, Spacer(1, 3 * mm)]
        except Exception:
            pass
    el += [Paragraph(texto_seguro(TITULO), titulo), Paragraph(f"{texto_seguro(SUBTITULO)} · versão de {date.today():%d/%m/%Y}", sub)]
    for nome, abertura, passos in SECOES:
        bloco = [Paragraph(texto_seguro(nome), h)]
        if abertura:
            bloco.append(Paragraph(_limpa(abertura), txt))
            bloco.append(Spacer(1, 1.5 * mm))
        bloco += [Paragraph(_limpa(p), passo, bulletText="•") for p in passos[:2]]
        el.append(KeepTogether(bloco))
        el += [Paragraph(_limpa(p), passo, bulletText="•") for p in passos[2:]]
    doc.build(el)
    return buf.getvalue()
