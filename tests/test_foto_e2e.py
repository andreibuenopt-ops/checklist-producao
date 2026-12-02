"""E2E (Chromium): foto escolhida pelo botão da câmera volta sozinha, é reduzida no aparelho
e chega ao Python quando o formulário é confirmado. Rode com E2E=1."""
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("E2E") != "1", reason="teste de navegador: rode com E2E=1")
ROOT = Path(__file__).resolve().parent.parent


def test_foto_da_camera_chega_no_formulario(tmp_path):
    from PIL import Image
    from playwright.sync_api import sync_playwright
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); porta = s.getsockname()[1]
    segredos = ROOT / ".streamlit" / "secrets.toml"
    tinha = segredos.exists()
    if not tinha:
        segredos.parent.mkdir(exist_ok=True)
        segredos.write_text('SUPABASE_URL="https://fake.supabase.co"\nSUPABASE_KEY="fake"\nAPP_BASE_URL="http://x"\n')
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(ROOT / "tests/e2e_apps/foto_app.py"),
                             "--server.port", str(porta), "--server.headless", "true", "--browser.gatherUsageStats", "false"],
                            cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{porta}/_stcore/health", timeout=1); break
            except Exception:
                time.sleep(0.5)
        foto = tmp_path / "f.jpg"
        Image.new("RGB", (3000, 2000), (200, 30, 30)).save(foto, quality=95)
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{porta}"); pg.wait_for_selector("text=AGUARDANDO", timeout=20000)
            camera = pg.locator("input[data-tipo=camera]")
            assert camera.get_attribute("capture") == "environment"          # abre a câmera direto
            camera.set_input_files(str(foto))
            pg.wait_for_selector("text=pronta(s)", timeout=15000)
            pg.get_by_role("button", name="Enviar").click()
            pg.wait_for_selector("text=RECEBIDAS=1", timeout=15000)
            tam = int(re.search(r"TAMANHOS=\[(\d+)\]", pg.inner_text("body")).group(1))
            assert 3000 < tam < 400_000                                      # reduzida no aparelho (original ~100 KB+ → 1280 px)
            assert "STATE=1" in pg.inner_text("body")                      # leitura por session_state (usada no envio)
            b.close()
    finally:
        proc.terminate()
        if not tinha:
            segredos.unlink(missing_ok=True)
