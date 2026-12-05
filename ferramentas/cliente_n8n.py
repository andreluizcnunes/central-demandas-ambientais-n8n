# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Cliente mínimo da API pública do n8n (adaptado do cliente_n8n.py da Aula 13, Seção 7.3)
# Requisitos: pip install httpx python-dotenv
# ============================================================
"""Operações administrativas da Central pela API pública do n8n.

A chave da API (N8N_API_KEY) e o endereço (N8N_URL) vêm de solucao-desafio/.env,
que fica fora do Git. Nenhuma lógica da Central roda aqui: o script apenas
lista, exporta e consulta execuções e Data tables, como a Aula 13 mostra.

Uso:
    python ferramentas/cliente_n8n.py listar
    python ferramentas/cliente_n8n.py exportar-todos entrega/workflows
    python ferramentas/cliente_n8n.py execucoes <id_workflow> [limite]
    python ferramentas/cliente_n8n.py linhas <tabela> [limite]
    python ferramentas/cliente_n8n.py contar
    python ferramentas/cliente_n8n.py protocolo <id_externo>
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ / ".env")
URL = os.environ.get("N8N_URL", "http://127.0.0.1:5678") + "/api/v1"
cliente = httpx.Client(base_url=URL, headers={"X-N8N-API-KEY": os.environ.get("N8N_API_KEY", "")}, timeout=120)

CAMPOS_GRAVAVEIS = ("name", "nodes", "connections", "settings")
PREFIXO = "Desafio 02 - "


def _todos(caminho: str, **params) -> list[dict]:
    itens, cursor = [], None
    while True:
        p = dict(params, limit=250)
        if cursor:
            p["cursor"] = cursor
        r = cliente.get(caminho, params=p)
        r.raise_for_status()
        corpo = r.json()
        itens += corpo["data"]
        cursor = corpo.get("nextCursor")
        if not cursor:
            return itens


def workflows() -> list[dict]:
    return [w for w in _todos("/workflows") if w["name"].startswith(PREFIXO)]


def tabelas() -> dict[str, str]:
    return {t["name"]: t["id"] for t in _todos("/data-tables")}


def listar() -> None:
    for wf in sorted(workflows(), key=lambda w: w["name"]):
        situacao = "publicado" if wf["active"] else "rascunho"
        print(f"{wf['id']}  {situacao:9}  {wf['name']}")


def _nome_arquivo(nome: str) -> str:
    base = nome.replace(PREFIXO, "")
    base = re.sub(r"[^\w]+", "-", base.lower(), flags=re.UNICODE).strip("-")
    trocas = str.maketrans("áàâãéêíóôõúç", "aaaaeeiooouc")
    return f"workflow{base.translate(trocas)}.json"


def exportar_todos(pasta: str) -> None:
    """Grava cada workflow sem dono, sem pinData e sem o id das credenciais (só o nome)."""
    destino = Path(pasta)
    destino.mkdir(parents=True, exist_ok=True)
    for resumo in workflows():
        r = cliente.get(f"/workflows/{resumo['id']}")
        r.raise_for_status()
        wf = r.json()
        saida = {"id": wf["id"], "name": wf["name"], "active": wf["active"]}
        saida.update({k: wf[k] for k in CAMPOS_GRAVAVEIS})
        for no in saida["nodes"]:
            for cred in (no.get("credentials") or {}).values():
                cred.pop("id", None)
        arquivo = destino / _nome_arquivo(wf["name"])
        texto = json.dumps(saida, ensure_ascii=False, indent=2) + "\n"
        arquivo.write_text(texto, encoding="utf-8")
        print(f"exportado: {wf['name']} -> {arquivo}")


def _ms(data_iso: str) -> float:
    return datetime.fromisoformat(data_iso.replace("Z", "+00:00")).timestamp() * 1000


def execucoes(id_workflow: str, limite: str = "10") -> None:
    r = cliente.get("/executions", params={"workflowId": id_workflow, "includeData": "true", "limit": int(limite)})
    r.raise_for_status()
    for ex in r.json()["data"]:
        inicio, fim = ex["startedAt"], ex.get("stoppedAt")
        duracao = (_ms(fim) - _ms(inicio)) / 1000 if fim else 0
        print(f"execução {ex['id']}  modo={ex['mode']}  situação={ex['status']}  {inicio}  {duracao:.2f} s")
        run = ((ex.get("data") or {}).get("resultData") or {}).get("runData") or {}
        for no, rodadas in run.items():
            for rodada in rodadas:
                saidas = (rodada.get("data") or {}).get("main", [])
                itens = "/".join(str(len(s or [])) for s in saidas)
                print(f"    {no:34} {rodada.get('executionTime', 0):6} ms  itens: {itens}")


def linhas(tabela: str, limite: str = "50") -> None:
    ids = tabelas()
    r = cliente.get(f"/data-tables/{ids[tabela]}/rows", params={"limit": int(limite)})
    r.raise_for_status()
    for linha in r.json()["data"]:
        print(json.dumps(linha, ensure_ascii=False))


def contar() -> None:
    for nome, ident in sorted(tabelas().items()):
        n = len(_todos(f"/data-tables/{ident}/rows"))
        print(f"{nome:16} {n:4} linhas")


def protocolo(id_externo: str) -> None:
    """Mostra o protocolo que esta instância deu a uma demanda (os números mudam a cada instância)."""
    achados = [d["protocolo"] for d in _todos(f"/data-tables/{tabelas()['demandas']}/rows") if d["id_externo"] == id_externo]
    if not achados:
        sys.exit(f"id_externo não encontrado em demandas: {id_externo}")
    print(achados[0])


if __name__ == "__main__":
    operacoes = {"listar": listar, "exportar-todos": exportar_todos, "execucoes": execucoes,
                 "linhas": linhas, "contar": contar, "protocolo": protocolo}
    if len(sys.argv) < 2 or sys.argv[1] not in operacoes:
        print(__doc__)
        sys.exit(1)
    operacoes[sys.argv[1]](*sys.argv[2:])
