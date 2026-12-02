"""Captura de fotos direto da câmera do celular, sem passar pela galeria.

Um componente (Streamlit Components v2) mostra dois botões: "📷 Tirar foto" (abre a câmera
traseira já no modo captura, e a foto volta sozinha para a tela) e "🖼️ Galeria". Cada foto é
REDUZIDA no próprio celular (lado 1280 px, JPEG) antes de ir para o servidor — sobe em poucos segundos
mesmo com sinal fraco, em vez de 4-8 MB da câmera. As fotos escolhidas ficam na tela (miniatura + ✕)
e só são enviadas ao banco quando o formulário é confirmado ("Atualizar respostas" etc.).
"""
import base64

import streamlit as st

_JS = r"""
export default function (component) {
  const { data, parentElement, setStateValue } = component;
  const G = (parentElement.__ck = parentElement.__ck || { fotos: [], ocupado: 0 });
  const max = data.restante;
  parentElement.innerHTML = '';
  const caixa = document.createElement('div');
  caixa.style.cssText = 'font-family:inherit;display:flex;flex-direction:column;gap:6px';
  const linha = document.createElement('div');
  linha.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap';
  const estilo = 'flex:1;min-width:130px;padding:10px 12px;border-radius:8px;border:1px solid #9994;background:#8881;font-size:15px;cursor:pointer';
  const msg = document.createElement('div');
  msg.style.cssText = 'font-size:13px;opacity:.8';
  const mini = document.createElement('div');
  mini.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap';

  function mk(rotulo, captura, multiplo) {
    const lb = document.createElement('label');
    lb.textContent = rotulo; lb.style.cssText = estilo + ';text-align:center;box-sizing:border-box';
    const inp = document.createElement('input');
    inp.type = 'file'; inp.accept = 'image/*'; inp.style.display = 'none';
    if (captura) inp.setAttribute('capture', 'environment');
    if (multiplo) inp.multiple = true;
    inp.dataset.tipo = captura ? 'camera' : 'galeria';
    inp.addEventListener('change', async () => {
      const arqs = [...inp.files]; inp.value = '';
      for (const a of arqs) {
        if (G.fotos.length + G.ocupado >= max) { msg.textContent = 'Limite de fotos atingido.'; break; }
        G.ocupado++; msg.textContent = 'Preparando foto…';
        try { G.fotos.push({ nome: a.name || 'foto.jpg', b64: await reduzir(a) }); }
        catch (e) { msg.textContent = 'Não consegui ler essa foto. Tente de novo.'; }
        G.ocupado--;
      }
      if (!G.ocupado) msg.textContent = G.fotos.length ? '✅ ' + G.fotos.length + ' foto(s) pronta(s). Confirme no botão do formulário para enviar.' : '';
      desenhar(); setStateValue('fotos', G.fotos.map(f => f.b64));
    });
    lb.appendChild(inp); return lb;
  }

  async function reduzir(arq) {
    const LADO = 1280;
    let bmp;
    try { bmp = await createImageBitmap(arq, { imageOrientation: 'from-image' }); }
    catch (e) { bmp = await new Promise((ok, err) => { const i = new Image(); i.onload = () => ok(i); i.onerror = err; i.src = URL.createObjectURL(arq); }); }
    const w = bmp.width || bmp.naturalWidth, h = bmp.height || bmp.naturalHeight;
    const k = Math.min(1, LADO / Math.max(w, h));
    const c = document.createElement('canvas'); c.width = Math.round(w * k); c.height = Math.round(h * k);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
    const url = c.toDataURL('image/jpeg', 0.72);
    return url.split(',')[1];
  }

  function desenhar() {
    mini.innerHTML = '';
    G.fotos.forEach((f, i) => {
      const w = document.createElement('div'); w.style.cssText = 'position:relative';
      const im = document.createElement('img'); im.src = 'data:image/jpeg;base64,' + f.b64;
      im.style.cssText = 'height:72px;border-radius:6px;display:block';
      const x = document.createElement('button'); x.type = 'button'; x.textContent = '✕';
      x.style.cssText = 'position:absolute;top:-6px;right:-6px;border-radius:50%;border:none;background:#c33;color:#fff;width:22px;height:22px;cursor:pointer';
      x.onclick = () => { G.fotos.splice(i, 1); desenhar(); setStateValue('fotos', G.fotos.map(f => f.b64)); };
      w.append(im, x); mini.appendChild(w);
    });
  }

  if (data.reset !== G.reset) { G.reset = data.reset; G.fotos = []; }
  if (max > 0) { linha.append(mk('📷 Tirar foto', true, false), mk('🖼️ Galeria', false, true)); }
  caixa.append(linha, msg, mini); parentElement.appendChild(caixa); desenhar();
}
"""

_componente = st.components.v2.component("ck_foto", js=_JS)


def captar_fotos(chave: str, restante: int, versao: int = 0) -> list[bytes]:
    """Mostra os botões de foto e devolve os JPEGs já escolhidos (lista de bytes).
    `versao`: aumente depois de enviar as fotos para limpar a seleção."""
    if restante <= 0:
        st.caption("Limite de fotos atingido.")
        return []
    res = _componente(
        key=f"ck_foto_{chave}_{versao}",
        data={"restante": restante, "reset": f"{chave}_{versao}"},
        on_fotos_change=lambda: None,
    )
    brutas = (res.fotos if res is not None and getattr(res, "fotos", None) else []) or []
    saida = []
    for b in brutas[:restante]:
        try:
            saida.append(base64.b64decode(b))
        except Exception:
            continue
    return saida


def ler_fotos(chave: str, versao: int = 0) -> list[bytes]:
    """Fotos escolhidas (JPEG em bytes) para essa chave — para usar DEPOIS de o formulário ser confirmado."""
    res = st.session_state.get(f"ck_foto_{chave}_{versao}")
    brutas = (res.get("fotos") if isinstance(res, dict) else getattr(res, "fotos", None)) or []
    saida = []
    for b in brutas:
        try:
            saida.append(base64.b64decode(b))
        except Exception:
            continue
    return saida
