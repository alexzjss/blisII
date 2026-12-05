# Klauz — checklist COGFRA para a banca

**Fontes → camada de contexto → IA → resposta com evidência.** Compras recebe a regra revisada, a data-limite e a fonte sem reler três PDFs. Tempos do [roteiro de cinco minutos](roteiro-demo.md); arquivos Python em `backend/app/`.

| Letra | Mecanismo no Klauz | Prova na demo |
|---|---|---|
| **C — Capturar:** de onde veio? | **Documentos** (`POST /api/contracts/{id}/documents`) registra ID e SHA-256. `extraction.py` associa cláusula, página e trecho, conferido no texto normalizado. O chip abre o **Visualizador de fonte** (`GET /api/documents/{id}/source`). | **2:55–3:40:** abra a fonte do aditivo e mostre página e trecho. |
| **O — Organizar:** o que altera o quê? | `AmendmentLink` liga aditivo a contrato, vigência e categorias. `Review.finding_id` e `Publication.finding_id` ligam decisão e publicação ao achado da execução. **Histórico** (`GET /api/contracts/{id}/history`) separa versões publicadas. | **1:25–2:05:** mostre a cadeia em **Achados** e a minuta ignorada. **2:05–2:55:** mostre **Histórico**, de 30 para 60 dias. |
| **G — Governar:** quem vê e decide? | `security.py` valida sessão e empresa. `main.py` exige revisão humana e fontes compartilhadas na publicação. O portal não mostra achados internos. Use só contratos sintéticos e mantenha credenciais fora do repositório e dos PDFs. | **2:05–2:55:** justifique e publique. **4:05–4:40:** mostre OCR em revisão. **4:40–5:00:** Horizonte não abre Alfa. |
| **F — Atualidade:** o que vale na data do caso? | `resolver.py` ordena aditivos pela **vigência**, não pelo upload, ignora a minuta e calcula o prazo corrido. O **Resumo** mantém a última publicação durante a revisão. | **0:25–2:55:** envie o aditivo e depois a minuta; mostre 30 dias antes e 60 dias / **30/01/2027** depois da publicação. |
| **R — Recuperar:** o que se aplica e o que falta? | `resolver.py` retorna valor, evidências, descartes e lacunas ou conflitos. A ferramenta `consultar_regra` em `agent.py` consulta contrato e categoria autorizados; para o cliente usa a publicação e sinaliza revisão pendente. | **1:25–2:05:** mostre **Atualização em revisão pelo escritório**. **2:55–3:40:** abra **O que a IA recebeu → consultar_regra**. |
| **A — Agentes:** consulta em tempo de execução? | `POST /api/agent/ask` chama ferramentas de `agent.py` e devolve citações e chamadas. `pesquisar_legislacao` consulta Basaltu via MCP, sem alterar a regra contratual. | **2:55–3:40:** pergunte prazo e data-limite de Alfa. **3:40–4:05:** abra a referência externa e contraste com o PDF. |

**Pontos fracos e menor próximo passo**

- **F/O — vigência e formalização:** passe a data do caso ao resolvedor para excluir aditivos futuros e exija `_is_formal` também para o contrato-base.
- **F/G — concorrência:** `worker.py` usa `max + 1`. Serialize a análise por contrato, garanta unicidade de `(contract_id, seq)` e teste com dois workers no PostgreSQL.
- **C/R — evidência:** página e cláusula podem conter vários fatos. Acrescente um identificador estável do trecho e aceite IDs antigos apenas quando inequívocos.
- **G/A — rotas secundárias:** confirme a integração dos controles: comparação e respostas ao cliente só com evidências publicadas; traces só para leitores autorizados a todas as empresas do contexto.
