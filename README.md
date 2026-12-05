# Klauz

Hub jurídico B2B2C que conecta escritórios e empresas clientes. O Klauz transforma contratos e aditivos em regras verificáveis, preserva a cadeia de evidências e exige revisão humana antes da publicação ao cliente.

## Rodar localmente

Requisitos: Docker Engine com Docker Compose v2. O build usa Node.js 20 LTS no estágio frontend e Python 3.12 no backend; não é necessário instalar Node para executar o stack.

```bash
cp .env.example .env
# Edite JWT_SECRET e POSTGRES_PASSWORD para um ambiente compartilhado.
docker compose up --build -d
docker compose exec app python -m app.seed
```

Abra [http://localhost:8000](http://localhost:8000). A API e a interface são servidas pela mesma aplicação; a saúde pode ser consultada em `/api/health`.

### Usuários de demonstração

Senha para todos: `klauz2026`.

| Perfil | E-mail |
|---|---|
| Advogada | `helena@klauz.demo` |
| Cliente Aurora | `compras@aurora.demo` |
| Cliente Horizonte | `juridico@horizonte.demo` |
| Administração (somente reset) | `admin@klauz.demo` |

Para restaurar a carteira inicial, execute `docker compose exec app python -m app.seed` ou chame `POST /api/admin/reset-demo` autenticado como admin. A extração é cacheada por hash SHA-256 e versão do prompt; depois da primeira carga, o reset reutiliza o cache.

## PDFs da demonstração

Os PDFs iniciais são gerados a partir de `data/seed/dataset.json`; os documentos da fase demo são gravados em `data/demo-uploads/` para upload manual durante a apresentação.

```bash
python3 scripts/generate_pdfs.py
```

O gerador cria arquivos com texto selecionável, cabeçalho contratual com as partes, cláusulas e paginação, além de `data/demo-uploads/pdf-sem-texto.pdf`, uma imagem sem camada de texto.

## AWS Bedrock e armazenamento

O worker usa Bedrock Converse com escolha forçada da ferramenta de extração. Configure `AWS_REGION` e `BEDROCK_MODEL_ID`. Para desenvolvimento, as credenciais seguem a cadeia padrão do boto3; para Compose, exporte as credenciais no terminal antes de subir o serviço. Elas são encaminhadas ao container pelo ambiente e não devem ser salvas no repositório ou em arquivos de configuração.

O agente também pode consultar legislação e precedentes pelo MCP público do Basaltu para contextualização geral. A chamada externa recebe somente o texto de `consulta`; PDFs, trechos de contratos, evidências e identificadores da empresa/carteira não são enviados. Os resultados são fontes externas e não substituem a regra contratual nem constituem parecer.

PDFs sem texto selecionável usam o Textract (`detect_document_text`) por página quando a role AWS tem permissão `textract:DetectDocumentText`. O documento recebe `ocr: true`, e achados baseados no texto reconhecido ficam em revisão obrigatória antes de qualquer publicação.

Por padrão, documentos ficam em armazenamento local privado no volume `app_storage`. Para S3 privado, defina `S3_BUCKET`; arquivos não são públicos e só são servidos por rotas que verificam a autorização.

## Deploy

1. Configure `.env` com `POSTGRES_PASSWORD`, `JWT_SECRET`, `DOMAIN`, `AWS_REGION` e `S3_BUCKET`.
2. Dê ao host credenciais temporárias ou uma role IAM com permissões mínimas para Bedrock e o bucket privado.
3. Inicie app, banco e Caddy com HTTPS:

```bash
docker compose --profile prod up --build -d
```

O Caddy solicita e renova certificados TLS para `DOMAIN`. O volume nomeado `postgres_data` persiste os dados e `app_storage` mantém arquivos locais se S3 estiver desativado. Faça backups destes volumes de acordo com a política operacional do ambiente.

## Arquitetura

- **Frontend:** React, TypeScript, Vite, Tailwind, React Router e TanStack Query. A interface em pt-BR atende advogada e clientes com fluxos isolados.
- **API:** FastAPI + SQLAlchemy 2, autenticação JWT e autorização aplicada em cada recurso. Advogados veem empresas atribuídas; clientes consultam apenas publicações e fontes compartilhadas citadas por elas.
- **Contexto:** PDFs são extraídos por página e cláusula; citações são verificadas contra o texto. A camada determinística resolve contrato e aditivos formalizados, por vigência efetiva, sem delegar precedência ao modelo.
- **Worker:** processo em background consulta documentos pendentes, extrai fatos via Bedrock, cria análises e achados e evita sobrescrita por análises antigas.
- **Revisão:** o escritório confirma ou corrige achados, compartilha as fontes e publica regras; clientes nunca recebem achados internos ou não publicados.
- **Dados:** PostgreSQL 16, arquivos privados em volume local ou bucket S3. `data/seed/dataset.json` contém apenas contratos sintéticos para a demonstração.

## Variáveis de ambiente

Veja `.env.example`. As principais são `DATABASE_URL`, `JWT_SECRET`, `COOKIE_SECURE`, `AWS_REGION`, `BEDROCK_MODEL_ID`, `S3_BUCKET`, `LOCAL_STORAGE_DIR`, `POSTGRES_PASSWORD`, `APP_PORT` e `DOMAIN`. Não coloque credenciais AWS em `.env`, commits, frontend ou logs.

## Testes

```bash
python -m pip install -r backend/requirements.txt
pytest -q
```

Os testes do resolvedor e autorização usam dados locais/SQLite e não chamam Bedrock.
