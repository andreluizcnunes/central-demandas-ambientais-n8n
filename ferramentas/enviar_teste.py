# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Envio de demandas de teste ao webhook de produção e conferência das tabelas
# Requisitos: pip install httpx python-dotenv
# ============================================================
"""Envia demandas fictícias de um arquivo JSON ao webhook de produção da recepção e mostra,
para cada id_externo, o HTTP, o protocolo, as linhas em `demandas` e os casos em `escalonamentos`.

Com --simultaneos N, envia N cópias da mesma demanda ao mesmo tempo (teste de reenvios sobrepostos).
Depois dos envios, lista as últimas execuções da recepção e do escalonamento, indicando se a
execução da recepção passou por algum nó de modelo.

O arquivo pode ter uma demanda (objeto) ou várias (lista).

Uso:
    python ferramentas/enviar_teste.py validacao/demanda-teste-falha.json FALHA-2026-0001
    python ferramentas/enviar_teste.py validacao/demandas-teste-retomada.json FALHA-2026-0002
    python ferramentas/enviar_teste.py validacao/demandas-teste-retomada.json FALHA-2026-0004 --simultaneos 2
    python ferramentas/enviar_teste.py validacao/demandas-teste-retomada.json FALHA-2026-0002 --somente-contar
"""
import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas"))
load_dotenv(RAIZ / ".env")
import cliente_n8n as api  # noqa: E402  (mesmo .env e mesma chave da API)

BASE = os.environ.get("N8N_URL", "http://127.0.0.1:5678")
WEBHOOK = f"{BASE}/webhook/desafio02-demandas"
NOS_MODELO = ("Classificar demanda", "Redigir resposta", "Revisar resposta")
NOMES = {"recepcao": "Desafio 02 - 1 Recepção de demandas", "escalonamento": "Desafio 02 - 2 Escalonamento humano",
         "falhas": "Desafio 02 - 7 Tratamento de falhas"}


def linhas(tabela: str) -> list[dict]:
    return api._todos(f"/data-tables/{api.tabelas()[tabela]}/rows")


def estado(id_externo: str) -> dict:
    demandas = [d for d in linhas("demandas") if d["id_externo"] == id_externo]
    protocolos = {d["protocolo"] for d in demandas}
    casos = [e for e in linhas("escalonamentos") if e["chave"] in protocolos]
    return {"id_externo": id_externo, "demandas": len(demandas), "protocolos": sorted(protocolos),
            "escalonado_na_demanda": [d["escalonado"] for d in demandas],
            "casos_na_fila": len(casos), "ids_dos_casos": [e["id"] for e in casos],
            "totais": {t: len(linhas(t)) for t in ("demandas", "escalonamentos", "falhas")}}


def enviar(demanda: dict, saida: list, indice: int) -> None:
    inicio = time.perf_counter()
    r = httpx.post(WEBHOOK, json=demanda, timeout=180,
                   headers={"X-Chave-Central": os.environ["DESAFIO02_CHAVE_WEBHOOK"]})
    try:
        corpo = r.json()
    except ValueError:
        corpo = r.text
    saida[indice] = {"http": r.status_code, "segundos": round(time.perf_counter() - inicio, 2), "corpo": corpo}


def ultimas_execucoes(desde: int) -> list[dict]:
    ids = {w["name"]: w["id"] for w in api.workflows()}
    resumo = []
    for chave, nome in NOMES.items():
        r = api.cliente.get("/executions", params={"workflowId": ids[nome], "limit": 10, "includeData": "true"})
        r.raise_for_status()
        for ex in r.json()["data"]:
            if int(ex["id"]) <= desde:
                continue
            run = ((ex.get("data") or {}).get("resultData") or {}).get("runData") or {}
            resumo.append({"workflow": chave, "execucao": int(ex["id"]), "status": ex["status"],
                           "nos_de_modelo": [n for n in NOS_MODELO if n in run],
                           "ultimo_no": ((ex.get("data") or {}).get("resultData") or {}).get("lastNodeExecuted"),
                           "nos": list(run)})
    return sorted(resumo, key=lambda e: e["execucao"])


def ultima_execucao_global() -> int:
    r = api.cliente.get("/executions", params={"limit": 1})
    r.raise_for_status()
    dados = r.json()["data"]
    return int(dados[0]["id"]) if dados else 0


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("arquivo")
    p.add_argument("id_externo")
    p.add_argument("--simultaneos", type=int, default=1)
    p.add_argument("--somente-contar", action="store_true")
    a = p.parse_args()
    dados = json.loads(Path(a.arquivo).read_text(encoding="utf-8"))
    demanda = next(d for d in (dados if isinstance(dados, list) else [dados]) if d["id_externo"] == a.id_externo)
    antes = estado(a.id_externo)
    print("ANTES ", json.dumps(antes, ensure_ascii=False))
    if a.somente_contar:
        return
    desde = ultima_execucao_global()
    respostas: list = [None] * a.simultaneos
    fios = [threading.Thread(target=enviar, args=(demanda, respostas, i)) for i in range(a.simultaneos)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    for i, resp in enumerate(respostas, 1):
        print(f"ENVIO {i}", json.dumps(resp, ensure_ascii=False))
    time.sleep(2)  # o Error workflow roda logo depois da execução que falhou
    print("DEPOIS", json.dumps(estado(a.id_externo), ensure_ascii=False))
    for ex in ultimas_execucoes(desde):
        print("EXEC  ", json.dumps(ex, ensure_ascii=False))


if __name__ == "__main__":
    main()
