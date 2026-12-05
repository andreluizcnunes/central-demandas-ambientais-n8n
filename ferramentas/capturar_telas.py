# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Capturas de tela da interface do n8n para a pasta de evidências
# Requisitos: pip install playwright python-dotenv && python -m playwright install chromium
# ============================================================
"""Entra no editor com a conta da instância de teste e captura as telas pedidas.

A senha vem do .env (fora do Git) e não aparece nas imagens. As capturas mostram
apenas dados fictícios do acervo.

Uso:
    python ferramentas/capturar_telas.py <pasta_saida> <id_execucao_recepcao>
    python ferramentas/capturar_telas.py <pasta_saida> <id_execucao_recepcao> <arquivo.png>
        (só a execução indicada, sem refazer as demais capturas)
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ / ".env")
BASE = os.environ.get("N8N_URL", "http://127.0.0.1:5678")
sys.path.insert(0, str(RAIZ / "ferramentas"))
import cliente_n8n as api  # noqa: E402  (o ID da recepção é lido pelo nome, em qualquer instância)


def main(saida: str, execucao: str, arquivo: str | None = None) -> None:
    recepcao = next(w["id"] for w in api.workflows() if w["name"] == "Desafio 02 - 1 Recepção de demandas")
    pasta = Path(saida)
    pasta.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pag = nav.new_page(viewport={"width": 1600, "height": 900}, locale="pt-BR", timezone_id="America/Cuiaba")
        pag.goto(f"{BASE}/signin")
        pag.locator("input[type=email], input[name=emailOrLdapLoginId]").first.fill(os.environ["N8N_OWNER_EMAIL"])
        pag.locator("input[type=password]").first.fill(os.environ["N8N_OWNER_PASSWORD"])
        pag.keyboard.press("Enter")
        pag.wait_for_url(lambda u: "/signin" not in u, timeout=30000)
        pag.wait_for_timeout(2500)

        def fechar_questionario():
            # Questionário opcional de personalização do primeiro acesso (Aula 13, Seção 2.3)
            if pag.get_by_text("Customize n8n to you").count():
                pag.keyboard.press("Escape")
                pag.wait_for_timeout(800)
            if pag.get_by_text("Customize n8n to you").count():
                pag.get_by_role("button", name="Get started").click()  # envia o questionário em branco
                pag.wait_for_timeout(1500)
            if pag.get_by_text("Get paid features for free").count():
                pag.get_by_text("Skip", exact=True).click()  # recusa a oferta de licença; nenhum e-mail é enviado
                pag.wait_for_timeout(1500)

        # 1. Lista de Executions de todos os workflows (não refeita na captura avulsa)
        if not arquivo:
            pag.goto(f"{BASE}/home/executions")
            pag.wait_for_timeout(4000)
            fechar_questionario()
            pag.screenshot(path=str(pasta / "01-lista-executions.png"))

        # 2. Execução real da recepção aberta
        pag.goto(f"{BASE}/workflow/{recepcao}/executions/{execucao}")
        pag.wait_for_url(f"**/workflow/{recepcao}/executions/{execucao}", timeout=30000)
        pag.wait_for_load_state("networkidle")
        pag.wait_for_timeout(4000)
        fechar_questionario()
        if pag.get_by_text("Production Checklist").count():  # painel de instância nova; fechá-lo é opcional
            try:
                caixa = pag.locator("div", has=pag.get_by_text("Production Checklist", exact=True)).last
                caixa.locator("button, [role=button], svg").first.click(timeout=3000)
                pag.wait_for_timeout(800)
            except Exception:
                pass
        pag.mouse.click(1000, 780)  # área vazia do canvas, só depois de a execução carregar
        pag.keyboard.press("1")  # atalho Zoom to Fit do canvas
        if f"/workflow/{recepcao}/executions/{execucao}" not in pag.url:
            raise SystemExit(f"a página saiu da execução pedida: {pag.url}")
        pag.wait_for_timeout(1500)
        pag.screenshot(path=str(pasta / (arquivo or "02-execucao-recepcao.png")))
        if arquivo:  # captura avulsa de uma execução
            nav.close()
            return
        # 2b. Mesmo execução com o nó de classificação aberto (saída completa com usage)
        try:
            alvo = pag.locator('[data-node-name="Classificar demanda"], [data-name="Classificar demanda"]').first
            if not alvo.count():
                alvo = pag.get_by_text("Classificar demanda", exact=True).first
            alvo.dblclick(timeout=8000, force=True)
            pag.wait_for_timeout(2500)
            pag.screenshot(path=str(pasta / "02b-execucao-recepcao-no-classificacao.png"))
            pag.keyboard.press("Escape")
        except Exception as erro:  # a captura extra é opcional
            print("captura 2b não feita:", str(erro).splitlines()[0])

        # 3. Data table de falhas
        pag.set_viewport_size({"width": 2600, "height": 700})
        pag.goto(f"{BASE}/home/datatables")
        pag.wait_for_timeout(3000)
        fechar_questionario()
        pag.get_by_text("falhas", exact=True).first.click()
        pag.wait_for_timeout(4000)
        pag.screenshot(path=str(pasta / "03-tabela-falhas.png"), full_page=True)
        print("url da tabela:", pag.url)
        nav.close()


if __name__ == "__main__":
    main(*sys.argv[1:4])
