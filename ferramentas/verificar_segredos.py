# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Conferência de segredos antes de commit, push e ZIP (Aula 10, Seção 10.1)
# ============================================================
"""Procura nos arquivos indicados os valores secretos do .env e padrões de chave.

Nunca imprime o valor encontrado: mostra só o arquivo e o nome da variável.
Sai com código 1 se encontrar algo.

Uso:
    python ferramentas/verificar_segredos.py entrega/ LEIA-ME.md
    python ferramentas/verificar_segredos.py --zip desafio-02-entrega.zip
    git diff --cached --name-only | xargs python ferramentas/verificar_segredos.py
"""
import re
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SENSIVEIS = ("OPENAI_API_KEY", "N8N_API_KEY", "DESAFIO02_CHAVE_WEBHOOK", "N8N_OWNER_PASSWORD")
PADROES = {
    "chave OpenAI": re.compile(r"sk-(proj-)?[A-Za-z0-9_-]{20,}"),
    "token GitHub": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "JWT/API n8n": re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"),
}


def segredos() -> dict[str, str]:
    env = RAIZ / ".env"
    valores = {}
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            if "=" in linha and not linha.lstrip().startswith("#"):
                k, v = linha.split("=", 1)
                if k.strip() in SENSIVEIS and len(v.strip()) >= 8:
                    valores[k.strip()] = v.strip().strip('"').strip("'")
    return valores


def conferir(nome: str, texto: str, valores: dict[str, str]) -> list[str]:
    achados = [f"{nome}: valor de {k}" for k, v in valores.items() if v in texto]
    achados += [f"{nome}: padrão de {rotulo}" for rotulo, rx in PADROES.items() if rx.search(texto)]
    return achados


def main(args: list[str]) -> int:
    valores, achados, total = segredos(), [], 0
    if args[:1] == ["--zip"]:
        with zipfile.ZipFile(args[1]) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                total += 1
                achados += conferir(info.filename, z.read(info).decode("utf-8", "ignore"), valores)
    else:
        for alvo in args or ["."]:
            p = Path(alvo)
            arquivos = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file()]
            for f in arquivos:
                if ".git" in f.parts or ".venv" in f.parts or f.name == ".env":
                    continue
                total += 1
                achados += conferir(str(f), f.read_text(encoding="utf-8", errors="ignore"), valores)
    print(f"{total} arquivos conferidos; {len(valores)} valores secretos do .env procurados; {len(achados)} ocorrências.")
    for a in achados:
        print("  ATENÇÃO:", a)
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
