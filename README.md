# Central de Demandas Ambientais

- **Aluno:** André Luiz Carvalho Nunes
- **Turma:** Fic_dev noturno

Projeto do Desafio 02 do curso de IA. Os sete workflows do n8n recebem e classificam demandas ambientais, registram protocolos, encaminham casos à equipe humana, atendem pelo chat e geram relatórios diários. O acervo de teste é fictício.

## Pré-requisitos

- n8n 2.42.5, com acesso à API pública.
- Python 3.11 ou mais recente e `curl`.
- Uma chave da API da OpenAI com acesso a `gpt-5.6-luna` e `text-embedding-3-small`.

## Preparar o n8n

Rode os comandos na raiz deste repositório. Gere primeiro os seis documentos da base e os dados para os testes.

```bash
python3 validacao/acervo/exemplos/gerar_dados.py
```

Para usar uma instância local dedicada, execute o comando abaixo. Se a porta 5678 estiver ocupada, escolha outra porta no host e ajuste `N8N_URL` no `.env`.

```bash
docker run -d --name desafio02-n8n \
  --publish 127.0.0.1:5678:5678 \
  --env TZ=America/Cuiaba \
  --env GENERIC_TIMEZONE=America/Cuiaba \
  --env N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=true \
  --env N8N_RESTRICT_FILE_ACCESS_TO=/home/node/.n8n-files/desafio02 \
  --volume desafio02_n8n_data:/home/node/.n8n \
  --volume desafio02_n8n_files:/home/node/.n8n-files \
  docker.n8n.io/n8nio/n8n:2.42.5
```

Abra `http://localhost:5678`, crie a conta proprietária e gere uma chave em **Settings → n8n API**. Prepare os arquivos da instância.

```bash
docker exec --user 0 desafio02-n8n mkdir -p \
  /home/node/.n8n-files/desafio02/documentos /home/node/.n8n-files/desafio02/relatorios
docker cp validacao/acervo/exemplos/documentos/. \
  desafio02-n8n:/home/node/.n8n-files/desafio02/documentos/
docker exec --user 0 desafio02-n8n chown -R node:node /home/node/.n8n-files/desafio02
```

Em uma instância existente, disponibilize os documentos e a pasta do relatório nos caminhos usados pelos workflows de ingestão e relatório.

## Importar e usar

Crie o `.env` a partir de `.env.example` e preencha `N8N_URL`, `N8N_API_KEY`, `DESAFIO02_CHAVE_WEBHOOK` e `OPENAI_API_KEY`. A chave do webhook é um valor seu e será usada no cabeçalho `X-Chave-Central`.

```bash
test -e .env || cp .env.example .env
chmod 600 .env
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Depois de preencher o `.env`, importe os workflows. O script cria as Data tables e as credenciais, religa as dependências pelos IDs da sua instância e publica os sete workflows.

```bash
.venv/bin/python ferramentas/importar_workflows.py entrega/workflows
```

Carregue a base e envie o lote de 24 demandas de teste. O script salva a conferência com o gabarito em `validacao/acervo/exemplos/dados/resultado_envio.json`. Use uma instância de teste vazia para obter um lote inicial completo.

```bash
set -a
. ./.env
set +a
curl --fail --silent --show-error -X POST "$N8N_URL/webhook/desafio02-recarregar-base" \
  -H "X-Chave-Central: $DESAFIO02_CHAVE_WEBHOOK"
.venv/bin/python validacao/acervo/exemplos/enviar_demandas.py
```

O chat fica em `/webhook/desafio02-assistente-sema/chat` na URL da instância. O relatório roda às 18h no fuso `America/Cuiaba`. Para gerá-lo sob demanda, use o comando abaixo. A saída fica em `relatorios/` na pasta de arquivos da instância.

```bash
curl --fail --silent --show-error -X POST "$N8N_URL/webhook/desafio02-gerar-relatorio" \
  -H "X-Chave-Central: $DESAFIO02_CHAVE_WEBHOOK"
```

O ZIP da entrega acadêmica é distribuído à parte e contém a documentação e as evidências dos testes originais.
