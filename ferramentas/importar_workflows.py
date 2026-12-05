# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Importa os sete JSON exportados em outra instância e religa as dependências
# Requisitos: pip install httpx python-dotenv
# ============================================================
"""Importa os workflows exportados (pasta workflows/) em uma instância n8n pela API pública.

Passos, na ordem 7, 2, 3, 4, 5, 6, 1:
1. Cria as Data tables demandas, escalonamentos e falhas, se faltarem (colunas da Etapa 1).
2. Cria as credenciais "OpenAI (curso)" e "X-Chave-Central" com os valores do .env, se faltarem.
3. Cria cada workflow, ou atualiza o de mesmo nome, e troca os IDs da instância de origem pelos
   IDs novos: sub-workflows chamados pelos nós Execute Sub-workflow e Call n8n Workflow Tool e o
   Error workflow em Settings. As credenciais são religadas pelo nome.
4. Publica os workflows, salvo com --sem-publicar.

O .env (fora do Git e do ZIP) precisa de N8N_URL, N8N_API_KEY, DESAFIO02_CHAVE_WEBHOOK e
OPENAI_API_KEY.

Uso:
    python ferramentas/importar_workflows.py workflows
    python ferramentas/importar_workflows.py workflows --sem-publicar
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import montar_workflows as m  # noqa: E402  (mesmo .env, mesmas tabelas e credenciais)

ORDEM = [7, 2, 3, 4, 5, 6, 1]


def carregar(pasta: Path) -> dict[int, dict]:
    arquivos = {}
    for arq in sorted(pasta.glob("workflow*.json")):
        wf = json.loads(arq.read_text(encoding="utf-8"))
        numero = next(k for k, v in m.NOMES.items() if v == wf["name"])
        arquivos[numero] = wf
    faltam = [k for k in ORDEM if k not in arquivos]
    if faltam:
        sys.exit(f"faltam os JSON dos workflows {faltam} em {pasta}")
    return arquivos


def religar(wf: dict, novos_ids: dict[str, str], creds: dict[str, dict]) -> dict:
    texto = json.dumps({"nodes": wf["nodes"], "connections": wf["connections"], "settings": wf["settings"]},
                       ensure_ascii=False)
    for antigo, novo in novos_ids.items():
        texto = texto.replace(f'"{antigo}"', f'"{novo}"')
    corpo = json.loads(texto)
    for no in corpo["nodes"]:
        for tipo, ref in (no.get("credentials") or {}).items():
            if ref.get("name") not in creds:
                sys.exit(f"credencial '{ref.get('name')}' do nó '{no['name']}' não existe na instância")
            ref["id"] = creds[ref["name"]]["id"]
    return {"name": wf["name"], **corpo}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("pasta", help="pasta com os sete JSON exportados (workflows/)")
    p.add_argument("--sem-publicar", action="store_true")
    a = p.parse_args()
    arquivos = carregar(Path(a.pasta))
    m.garantir_tabelas()
    refs = m.garantir_credenciais()
    creds = {r["name"]: r for r in refs.values()}
    existentes = {w["name"]: w["id"] for w in m.listar("/workflows")}
    novos_ids: dict[str, str] = {}
    for numero in ORDEM:
        wf = arquivos[numero]
        corpo = religar(wf, novos_ids, creds)
        if wf["name"] in existentes:
            r = m.api.put(f"/workflows/{existentes[wf['name']]}", json=corpo)
        else:
            r = m.api.post("/workflows", json=corpo)
        if r.status_code >= 400:
            sys.exit(f"falha ao gravar {wf['name']}: {r.status_code} {r.text[:800]}")
        novo = r.json()["id"]
        novos_ids[wf["id"]] = novo
        print(f"importado: {wf['name']}  {wf['id']} -> {novo}")
    if not a.sem_publicar:
        for numero in ORDEM:
            ident = novos_ids[arquivos[numero]["id"]]
            r = m.api.post(f"/workflows/{ident}/publish", json={"name": "importação do pacote de entrega"})
            if r.status_code >= 400:
                sys.exit(f"falha ao publicar {m.NOMES[numero]}: {r.status_code} {r.text[:800]}")
            print(f"publicado: {m.NOMES[numero]}")
    print(json.dumps({m.NOMES[k]: novos_ids[arquivos[k]["id"]] for k in sorted(arquivos)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
