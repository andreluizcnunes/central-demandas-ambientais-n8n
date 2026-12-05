# ============================================================
# Desafio 02 - Central de Demandas Ambientais com n8n
# Monta desafio-02-entrega.zip e confere o pacote extraído
# Requisitos: só a biblioteca padrão do Python
# ============================================================
"""Monta o pacote de entrega a partir do repositório e confere o resultado extraído.

Conteúdo do ZIP, com caminhos relativos à pasta extraída:
- raiz: o material de entrega/ (workflows/, evidencias/, resultado_envio.json, relatório,
  conversas.md), o LEIA-ME.md adaptado, requirements.txt e .env.example (sem valores);
- ferramentas/: os scripts usados no passo a passo;
- validacao/: registros das etapas, demandas e roteiros de teste, saídas brutas e o acervo fictício
  (scripts fornecidos, demandas.json, gabarito.csv e os seis documentos da base).

Adaptações feitas só na cópia do pacote:
- no LEIA-ME.md, o prefixo entrega/ some, porque esse material fica na raiz; os blocos marcados
  <!-- so-repositorio --> ... <!-- /so-repositorio --> saem, e os comentários <!-- so-pacote ... -->
  viram texto;
- nos .md de validacao/, ../entrega/ vira ../.
A mesma versão adaptada do LEIA-ME é gravada em entrega/LEIA-ME.md.

Ficam fora: .env, .git, .venv, caches, bancos do n8n, CLAUDE.md, CORRECOES.md, a saída local
validacao/acervo/exemplos/dados/resultado_envio.json e este script.

Depois de gravar, o script testa a integridade do ZIP, extrai em uma pasta separada e confere
todos os links locais dos .md (arquivo e âncora) e os caminhos citados nos comandos do LEIA-ME.

Uso:
    python ferramentas/montar_entrega.py                       # monta e confere
    python ferramentas/montar_entrega.py --conferir-somente    # só confere o ZIP existente
"""
import argparse
import re
import shutil
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ZIP = RAIZ / "desafio-02-entrega.zip"
FERRAMENTAS = ["cliente_n8n.py", "importar_workflows.py", "montar_workflows.py", "enviar_teste.py",
               "conversar.py", "capturar_telas.py", "verificar_segredos.py"]
FORA = {".env", ".git", ".venv", "__pycache__", ".pytest_cache", ".n8n"}
SAIDA_LOCAL = "validacao/acervo/exemplos/dados/resultado_envio.json"
DATA_FIXA = (2026, 12, 5, 0, 0, 0)


def adaptar_leia_me(texto: str) -> str:
    texto = re.sub(r"<!-- so-repositorio -->.*?<!-- /so-repositorio -->\n?", "", texto, flags=re.S)
    texto = re.sub(r"<!-- so-pacote\n(.*?)-->\n", r"\1", texto, flags=re.S)
    return texto.replace("entrega/", "")


def arquivos_do_pacote() -> dict[str, bytes]:
    itens: dict[str, bytes] = {}
    entrega = RAIZ / "entrega"
    for arq in sorted(entrega.rglob("*")):
        rel = arq.relative_to(entrega).as_posix()
        if arq.is_file() and rel != "LEIA-ME.md" and not (set(arq.relative_to(entrega).parts) & FORA):
            itens[rel] = arq.read_bytes()
    itens["LEIA-ME.md"] = adaptar_leia_me((RAIZ / "LEIA-ME.md").read_text(encoding="utf-8")).encode("utf-8")
    (entrega / "LEIA-ME.md").write_bytes(itens["LEIA-ME.md"])  # entrega/ espelha a raiz do pacote
    itens["requirements.txt"] = (RAIZ / "requirements.txt").read_bytes()
    itens[".env.example"] = (RAIZ / ".env.example").read_bytes()
    for nome in FERRAMENTAS:
        itens[f"ferramentas/{nome}"] = (RAIZ / "ferramentas" / nome).read_bytes()
    for arq in sorted((RAIZ / "validacao").rglob("*")):
        rel = arq.relative_to(RAIZ).as_posix()
        if not arq.is_file() or rel == SAIDA_LOCAL or set(arq.relative_to(RAIZ).parts) & FORA or arq.suffix == ".pyc":
            continue
        dados = arq.read_bytes()
        if arq.suffix == ".md":
            dados = dados.decode("utf-8").replace("../entrega/", "../").encode("utf-8")
        itens[rel] = dados
    return itens


def gravar(itens: dict[str, bytes]) -> None:
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for nome in sorted(itens):
            info = zipfile.ZipInfo(nome, DATA_FIXA)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, itens[nome])
    print(f"ZIP gravado: {ZIP.name} ({ZIP.stat().st_size // 1024} KB, {len(itens)} arquivos)")


def ancoras(md: str) -> set[str]:
    saida, vistos = set(), {}
    for linha in md.splitlines():
        m = re.match(r"#{1,6}\s+(.*)", linha)
        if not m:
            continue
        t = re.sub(r"[`*_]", "", m.group(1)).strip().lower()
        t = "".join(c for c in t if c.isalnum() or c in " -" or unicodedata.category(c).startswith("L"))
        t = t.replace(" ", "-")
        n = vistos.get(t, 0)
        vistos[t] = n + 1
        saida.add(t if n == 0 else f"{t}-{n}")
    return saida


def conferir(pasta: Path) -> int:
    problemas = []
    nomes = [p.relative_to(pasta).as_posix() for p in pasta.rglob("*")]
    for n in nomes:
        partes = set(n.split("/"))
        if partes & FORA or n.endswith((".sqlite", ".sqlite3", ".pyc")) or n in ("CLAUDE.md", "CORRECOES.md"):
            problemas.append(f"arquivo que não deveria estar no pacote: {n}")
    links = 0
    for md in sorted(pasta.rglob("*.md")):
        texto = md.read_text(encoding="utf-8")
        sem_codigo = re.sub(r"```.*?```", "", texto, flags=re.S)
        for alvo in re.findall(r"\]\(([^)\s]+)\)", sem_codigo):
            if re.match(r"(https?|mailto):", alvo):
                continue
            links += 1
            caminho, _, ancora = alvo.partition("#")
            destino = (md.parent / caminho).resolve() if caminho else md
            if not destino.exists():
                problemas.append(f"{md.relative_to(pasta)}: link sem destino: {alvo}")
            elif ancora and destino.suffix == ".md" and ancora not in ancoras(destino.read_text(encoding="utf-8")):
                problemas.append(f"{md.relative_to(pasta)}: âncora inexistente: {alvo}")
    leia = (pasta / "LEIA-ME.md").read_text(encoding="utf-8")
    trechos = re.findall(r"```.*?```", leia, flags=re.S) + re.findall(r"`([^`\n]+)`", leia)
    citados = set()
    for t in trechos:
        for c in re.findall(r"(?<![\w/.:-])((?:ferramentas|validacao|workflows|evidencias)/[\w./-]*|requirements\.txt|\.env\.example)", t):
            c = c.rstrip(".")
            if "<" in c or "*" in c or c.endswith("/") and (pasta / c).is_dir():
                continue
            citados.add(c)
    for c in sorted(citados):
        if c == SAIDA_LOCAL:  # criado pelo enviar_demandas.py na primeira execução
            continue
        if not (pasta / c).exists():
            problemas.append(f"LEIA-ME.md: caminho citado em comando ou código não existe no pacote: {c}")
    if "entrega/" in leia:
        problemas.append("LEIA-ME.md ainda cita o prefixo entrega/")
    print(f"conferência: {len(nomes)} entradas, {links} links locais, {len(citados)} caminhos citados no LEIA-ME")
    for p in problemas:
        print("  PROBLEMA:", p)
    print("  nenhum problema encontrado" if not problemas else f"  {len(problemas)} problema(s)")
    return len(problemas)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--conferir-somente", action="store_true")
    p.add_argument("--pasta-extracao", help="pasta vazia para extrair o ZIP (padrão: temporária)")
    a = p.parse_args()
    if not a.conferir_somente:
        gravar(arquivos_do_pacote())
    with zipfile.ZipFile(ZIP) as z:
        ruim = z.testzip()
        if ruim:
            sys.exit(f"ZIP corrompido: {ruim}")
        print(f"integridade: {len(z.namelist())} arquivos com CRC correto")
        destino = Path(a.pasta_extracao) if a.pasta_extracao else Path(tempfile.mkdtemp(prefix="entrega-"))
        if destino.exists() and any(destino.iterdir()):
            sys.exit(f"a pasta de extração precisa estar vazia: {destino}")
        destino.mkdir(parents=True, exist_ok=True)
        z.extractall(destino)
    total = conferir(destino)
    print(f"pasta extraída: {destino}")
    if not a.pasta_extracao:
        shutil.rmtree(destino)
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
