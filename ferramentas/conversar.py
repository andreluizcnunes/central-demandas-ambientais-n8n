# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Bateria de conversas com o assistente pelo endpoint do chat hospedado
# (mesmo método do conversa_clara.py da Aula 16, Seção 6.2)
# Requisitos: pip install httpx python-dotenv
# ============================================================
"""Envia os roteiros ao chat publicado e mede, por turno, tempo, ferramentas e tokens.

Cada mensagem é um POST em /webhook/<id>/chat com action=sendMessage e o sessionId do
roteiro, exatamente como a página do chat hospedado faz. Depois de cada resposta, o script
lê a execução correspondente pela API pública (includeData=true) e extrai as ferramentas
acionadas, o número de chamadas ao modelo e os tokens que o n8n anotou no nó do modelo,
indicando quando o valor é a estimativa do n8n (tokenUsageEstimate).

Uso:
    python ferramentas/conversar.py validacao/roteiros-chat.json validacao/conversas-bruto.json
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ / ".env")
BASE = os.environ.get("N8N_URL", "http://127.0.0.1:5678")
CHAT = f"{BASE}/webhook/desafio02-assistente-sema/chat"
API = httpx.Client(base_url=BASE + "/api/v1", headers={"X-N8N-API-KEY": os.environ["N8N_API_KEY"]}, timeout=60)
FERRAMENTAS = ("consultar_base_sema", "consultar_protocolo", "abrir_atendimento_humano")


def id_workflow() -> str:
    r = API.get("/workflows", params={"limit": 100})
    return next(w["id"] for w in r.json()["data"] if w["name"] == "Desafio 02 - 5 Assistente da Central")


def ultima_execucao(wf: str, depois_de: int) -> dict | None:
    for _ in range(20):
        r = API.get("/executions", params={"workflowId": wf, "limit": 1, "includeData": "true"})
        dados = r.json()["data"]
        if dados and int(dados[0]["id"]) > depois_de and dados[0].get("stoppedAt"):
            return dados[0]
        time.sleep(0.5)
    return None


def medir(ex: dict) -> dict:
    run = ex["data"]["resultData"]["runData"]
    ferramentas = [n for n in run if n in FERRAMENTAS for _ in run[n]]
    chamadas, entrada, saida, estimado = 0, 0, 0, False
    for rodada in run.get("OpenAI Chat Model", []):
        chamadas += 1
        for saidas in (rodada.get("data") or {}).get("ai_languageModel", []):
            for item in saidas or []:
                j = item.get("json", {})
                uso = j.get("tokenUsage")
                if not uso and j.get("tokenUsageEstimate"):
                    uso, estimado = j["tokenUsageEstimate"], True
                if uso:
                    entrada += uso.get("promptTokens", 0)
                    saida += uso.get("completionTokens", 0)
    inicio = ex["startedAt"].replace("Z", "+00:00")
    fim = ex["stoppedAt"].replace("Z", "+00:00")
    from datetime import datetime
    dur = (datetime.fromisoformat(fim) - datetime.fromisoformat(inicio)).total_seconds()
    return {"execucao": ex["id"], "status": ex["status"], "duracao_execucao_s": round(dur, 2),
            "ferramentas": ferramentas, "chamadas_modelo": chamadas, "tokens_entrada": entrada,
            "tokens_saida": saida, "tokens_total": entrada + saida, "tokens_estimados_pelo_n8n": estimado}


def main() -> None:
    roteiros = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    saida = Path(sys.argv[2])
    wf = id_workflow()
    r = API.get("/executions", params={"workflowId": wf, "limit": 1})
    ultimo = int(r.json()["data"][0]["id"]) if r.json()["data"] else 0
    resultado = []
    with httpx.Client(timeout=180) as cliente:
        for rot in roteiros:
            turnos = []
            for msg in rot["mensagens"]:
                inicio = time.perf_counter()
                resp = cliente.post(CHAT, json={"action": "sendMessage", "sessionId": rot["sessao"], "chatInput": msg})
                segundos = time.perf_counter() - inicio
                try:
                    texto = resp.json().get("output", resp.text)
                except ValueError:
                    texto = resp.text
                ex = ultima_execucao(wf, ultimo)
                med = medir(ex) if ex else {}
                if ex:
                    ultimo = int(ex["id"])
                turno = {"cidadao": msg, "assistente": texto, "http": resp.status_code,
                         "tempo_resposta_s": round(segundos, 2), **med}
                turnos.append(turno)
                print(f"[{rot['roteiro']}] {segundos:4.1f} s  exec {med.get('execucao')}  {med.get('ferramentas')}  "
                      f"{med.get('tokens_total')} tok{' (est.)' if med.get('tokens_estimados_pelo_n8n') else ''}")
                print(f"    > {msg}\n    < {texto}\n")
            resultado.append({**rot, "turnos": turnos})
    saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
