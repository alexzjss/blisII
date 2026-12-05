# Klauz — Revisão do PRD e plano de implementação inicial

Base: PRD "CLM com cérebro jurídico" v1.0 + Guia dos participantes BLIS II (trilha 1 — revisão estruturada).

## 1. Diagnóstico

O PRD descreve um CLM completo (12 RFs, 19 critérios de aceite, admin, alertas, ciclo de vida, backups). A banca **não dá bônus por complexidade** e pontua assim:

| Peso | Critério | O que o PRD já cobre | Risco atual |
|---|---|---|---|
| 30 | Engenharia de contexto | Exige camada consumida pela IA, vigência, visibilidade | Não define **como** a camada resolve a regra vigente nem o que a IA recebe. É o ponto mais importante e está vago. |
| 25 | Funcionamento e correção (2 testes) | AC-02/AC-03 são exatamente os testes do guia | Escopo grande demais para hoje: risco de demo quebrada. |
| 20 | Rastreabilidade e risco | Evidência por achado, lacunas, conflitos | Nada garante que o trecho citado existe de fato no PDF (a IA pode inventar a citação). |
| 15 | Valor para a equipe | Dor bem descrita (compras + escritório) | Falta o B2B2C ficar visível: advogado revisa → cliente consulta com confiança. |
| 10 | Pitch | — | Fora do sistema; demo precisa caber em ~2 min. |

Conclusão: manter a essência (contrato → aditivo → regra aplicável → resposta com fonte, revisão humana antes de publicar, isolamento) e **cortar tudo que não pontua hoje**.

## 2. Mudanças propostas (precisam do seu OK)

1. **Nome e posicionamento:** Klauz — hub B2B2C: escritório (advogado) ↔ empresa cliente, com IA sobre um contexto revisado e rastreável.
2. **Camada de contexto determinística (núcleo, 30 pts).** A IA não decide qual documento vale. Fluxo:
   - **Captura:** PDF → texto por página → cláusulas com ID estável (`doc:versão:página:cláusula`) + hash do arquivo.
   - **Extração (IA, por documento):** fatos estruturados por cláusula (categoria, valor, unidade, marco, trecho literal) e, nos aditivos, a relação "altera contrato X, cláusula Y, a partir de data Z", com situação (assinado / minuta).
   - **Verificação anti-alucinação:** todo trecho citado é conferido literalmente contra o texto extraído; se não bater, o achado vira "revisão necessária".
   - **Resolução (código, sem IA):** só documentos do mesmo contrato e empresa, só formalizados, ordenados por data de vigência (não por upload), aplicando o alcance da alteração → regra vigente + cadeia de evidências + flags de lacuna/conflito.
   - **Agente (Bedrock, tool use):** a IA só acessa o contexto por ferramentas com permissão aplicada no backend: `buscar_regra(contrato, categoria)`, `listar_carteira()`, `abrir_fonte(evidência)`, `abrir_duvida()`. Cliente só vê o que foi publicado.
   - **Painel "O que a IA recebeu":** mostra na demo o pacote de contexto entregue ao modelo. Prova direta do critério de 30 pts.
3. **Escopo de hoje (fatia vertical):**
   - Seed: 1 escritório, 2 empresas (isolamento), 10 contratos sintéticos + aditivos, 1 advogado, 1 usuário cliente por empresa.
   - Advogado: carteira (tabela de renovação/aviso/data-limite/situação/fonte), upload de aditivo, revisão e publicação por achado (com justificativa).
   - Cliente: portal com conclusões publicadas, estado "atualização em revisão" e chat com fontes clicáveis.
   - Prazo de aviso calculado (dias corridos) quando houver data-base; senão, "revisão necessária".
   - Categorias: **renovação e aviso** primeiro. Rescisão e limitação de responsabilidade entram no mesmo extrator, mas só se sobrar tempo.
4. **Cortes para depois do evento (o PRD continua valendo como roadmap):** telas de administração (usuários vêm do seed), Cognito/recuperação de senha, timeline de negociação, ciclo de etapas, avisos configuráveis, dúvidas com fluxo completo (fica só "abrir dúvida" simples), backups/rollback formais, OCR.
5. **Testes de demo (entrada → esperado → observado → fonte):**
   - T1: carteira inicial → Alfa = 30 dias, fonte cláusula X.
   - T2: aditivo de Alfa (60 dias) → pendente para o cliente → advogado publica → Alfa = 60; os outros 9 sem alteração (diff antes/depois na tela).
   - Extras de risco: minuta de 90 dias não altera a regra vigente; aditivo de outra empresa não se aplica; referência a aditivo ausente → revisão necessária.

## 3. Arquitetura proposta (rápida e confiável)

| Camada | Escolha | Motivo |
|---|---|---|
| Backend | Python FastAPI | Bom para PDF (pypdf) e Bedrock (boto3), rápido de escrever e testar |
| Frontend | React + Vite + TypeScript, servido pelo próprio backend | Um único artefato para publicar |
| Banco | PostgreSQL | Modelo relacional = o contexto (contrato ↔ documento ↔ cláusula ↔ achado ↔ publicação) |
| Arquivos | S3 privado (acesso mediado pelo backend) | Requisito do PRD |
| IA | Bedrock `us.anthropic.claude-sonnet-4-5` (extração e agente); Haiku 4.5 como fallback | **Já testado nesta conta: responde em us-east-1** |
| Deploy | 1 EC2 com Docker Compose (app + Postgres em volume EBS) + HTTPS via Caddy | Mais rápido e previsível que App Runner + RDS + VPC para hoje |
| Auth | Login por e-mail/senha com usuários do seed, JWT, autorização no backend | P-01 simplificado |

Verificado agora: as credenciais têm acesso de leitura a S3, EC2, RDS, App Runner, Cognito, DynamoDB e Bedrock. Escrita ainda não foi testada.

## 4. Riscos

- **Conta de workshop (WSParticipantRole):** as credenciais expiram e a conta pode ser apagada depois do evento. Grave um vídeo de backup cedo.
- **Dados:** usar só contratos sintéticos (o guia proíbe documentos reais de clientes).
- **Determinismo da demo:** cachear a extração por hash do documento, para que a rodada da banca não dependa de uma nova chamada de extração.
