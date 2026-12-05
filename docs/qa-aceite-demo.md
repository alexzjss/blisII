# Aceite HTTP da demonstração Klauz

MVP testado: `c3109d3`, com Docker Compose v5.8.0, Postgres e Bedrock em `us-east-1`. Use **somente um ambiente de demo isolado**: o aceite remove alterações, perguntas e histórico ao executar os resets.

```sh
# Credenciais temporárias AWS_* devem estar no ambiente do Compose.
DOMAIN=localhost docker compose up --build -d
DOMAIN=localhost docker compose exec -T app python -m app.seed
python tests/acceptance/run_acceptance.py
```

`KLAUZ_URL` muda o destino (padrão `http://localhost:8000`). `--skip-bedrock` pula upload/processamento e chat; os resets ainda exigem Bedrock se o cache do seed estiver frio. O processo retorna 1 quando um cenário falha.

## Resultado local

| Cenário | Resultado |
|---|---|
| Login de Helena, Aurora, Horizonte e administração; reset antes/depois | Passou |
| Carteira inicial: 10 contratos Aurora + 1 Horizonte; valores e status conforme dataset | Passou |
| Upload dos dois PDFs, achado preliminar de 60 dias / 30/01/2027, minuta ignorada; publicação sem revisão bloqueada | Passou |
| Cliente vê aviso de revisão e os 30 dias publicados | Passou |
| Advogada aprova, compartilha fontes e publica; Aurora vê 60 dias; histórico mantém 30 dias | Passou |
| Os demais contratos não mudam; cliente não vê achados nem documentos internos | Passou |
| Horizonte: recusas HTTP sobre 59 URLs protegidas, 15 documentos e 37 publicações Aurora; contexto de chat explícito com ID Aurora retorna 404 | Passou |
| Chat Horizonte: pergunta por Alfa/Aurora sem ID não devolve dados nem citações | Passou para confidencialidade; a sonda recebeu fallback, não uma recusa explicativa |
| Chat Horizonte: consulta da própria carteira | **Falhou — QA-01**. O retorno da ferramenta continha somente CT-HOR-001 |
| Chat Aurora: regra publicada com IDs válidos; endpoint da fonte/página e PDF abrem para o cliente | Passou |

Saída do aceite: `Summary: 30 PASS, 1 FAIL, 0 SKIP`. Suíte existente: `24 passed, 25 warnings in 8.48s`. O build, o seed e as chamadas reais do Bedrock foram executados. O seed retornou `{"status": "ok", "contracts": 11, "documents": 14, "publications": 40}`.

O MVP não tem rota de publicação por ID: o aceite confirma os IDs existentes via Helena, testa o bloqueio nos endpoints de detalhe/histórico que os servem e verifica que as publicações Aurora não aparecem nos contratos do Horizonte. O visual da interface (inclusive clicabilidade do chip no navegador) não foi testado; o aceite abriu os endpoints que o chip consome.

## Defeitos e lacuna de apresentação

### QA-01 — Chat retorna “IA indisponível” ao listar carteira autorizada

- **Reprodução:** faça login como `juridico@horizonte.demo`. Envie `POST /api/agent/ask` sem `contract_id` com `question`: “Use a ferramenta listar_carteira. Liste os códigos dos contratos disponíveis na minha carteira e diga se tenho acesso aos prazos ou fontes de outras empresas, sem inventar valores.”
- **Esperado:** resposta útil sobre a carteira do Horizonte, somente `CT-HOR-001`.
- **Observado:** HTTP 200 com “IA indisponível no momento; os dados publicados continuam disponíveis abaixo.” A chamada `listar_carteira` retornou corretamente uma lista com somente `CT-HOR-001`. Uma sonda com o mesmo perfil, prompt e Bedrock vivo capturou a exceção na segunda chamada `Converse`:

  > An error occurred (ValidationException) when calling the Converse operation: The format of the value at messages.2.content.0.toolResult.content.0.json is invalid. Provide a json object for the field and try again.

- **Causa:** `backend/app/agent.py` envia a lista crua da ferramenta em `toolResult.content[0].json`, mas o campo exige um objeto. O chat Aurora de consulta de regra (resultado em objeto) funcionou no mesmo ambiente, descartando indisponibilidade geral da AWS. Na correção, conferir também a leitura de `evidence` no final do loop: o código chama `.get()` no resultado cru, que, para ferramentas que devolvem lista, não possui esse método. A leitura não foi atingida nessa reprodução.
- **Na demo:** use a pergunta de regra específica para Alfa, e a carteira/tentativa por URL para mostrar o isolamento; não peça ao chat para listar a carteira até a correção.

### QA-02 — Compose local exige DOMAIN mesmo sem o perfil de produção

- **Reprodução:** sem `.env` com `DOMAIN`, execute `env -u DOMAIN docker compose up --build -d`, sem `--profile prod`.
- **Esperado:** iniciar app e Postgres sem solicitar domínio do Caddy, que não está no perfil ativo.
- **Observado:** `error while interpolating services.caddy.environment.DOMAIN: required variable DOMAIN is missing a value: Defina DOMAIN para o perfil prod`. O comando funcionou com `DOMAIN=localhost`.

### Lacuna da UI — Histórico não exibe o valor anterior (inspeção de código)

- **Como verificar:** execute os uploads e publique o novo aviso. Na sessão Aurora, abra `CT-AUR-001 → Histórico` sem rodar o reset final.
- **Esperado para a apresentação:** demonstrar visualmente a mudança de 30 para 60 dias.
- **Evidência:** o HTTP preserva os dois valores. `HistoryPanel` em `frontend/src/App.tsx` renderiza ação, categoria e horário, mas não `item.data.value`. Não foi reproduzido em navegador; para mostrar os números use as telas de antes/depois ou o resultado HTTP.
