# Cruzamento do PRD com o guia BLIS II

**Data:** 05/12/2026\
**Base do produto:** PRD — CLM com cérebro jurídico, versão 1.0\
**Base do evento:** BLIS II — Guia dos participantes, 5 páginas\
**Objeto:** aderência documental, referências citadas, lacunas de entrega e prioridades de demonstração

## 1. Conclusão

O PRD contempla o caso central da trilha 1: relacionar contratos e aditivos para identificar renovação automática e prazo de aviso por fornecedor, com evidências, e atualizar apenas o resultado afetado quando um aditivo altera a regra.

Também contempla os seis elementos do COGFRA. A principal lacuna não está na ideia: está em produzir as evidências de execução, definir o pacote de apresentação e demonstrar valor dentro de quatro minutos.

O escopo do CLM é mais amplo que o recorte exigido pelo evento. Isso é uma decisão legítima de produto, mas exige prioridade explícita para que cadastros, funcionalidades secundárias e infraestrutura não atrasem a prova central.

Esta análise não atribui nota e não certifica funcionamento. Foram comparados o guia e o PRD; código, aplicação publicada e resultados de execução não foram auditados.

### Esclarecimento sobre “escritórios”

O PDF não apresenta uma lista de escritórios de advocacia. As referências de soluções são **Legora, Harvey Vault e Strattum**. **MCP** aparece como referência de arquitetura.

Para cobrir a intenção do pedido, este documento cruza o PRD tanto com essas referências quanto com todos os requisitos, entregas e critérios de pontuação do guia.

As comparações com as soluções se limitam ao uso descrito no próprio guia. Não constituem pesquisa de mercado, comparação de funcionalidades atuais ou afirmação de superioridade competitiva.

## 2. Fontes e limites

- Guia: **BLIS II — Guia dos participantes.pdf**, fornecido pelo grupo para esta análise.
- PRD: [CLM com cérebro jurídico v1.0](PRD-CLM-Cerebro-Juridico-v1.0.md).
- Não foram modificadas decisões do PRD por esta análise.
- “Coberto no PRD” significa requisito previsto; não significa requisito implementado ou comprovado.
- As sugestões de apresentação e prioridade abaixo são recomendações.

## 3. Missão e requisitos gerais

| Exigência do guia | Local no guia | Cobertura no PRD | Avaliação e próxima evidência |
|---|---|---|---|
| Escolher uma empresa e uma dor concreta | p. 1 | §§ 2 e 3: escritório especializado, empresas clientes e revisão de fornecedores | Coberto. No pitch, explicar o escritório como operador e compras como equipe beneficiada, para evitar ambiguidade sobre quem sofre a dor. |
| Identificar quem faz a tarefa, quando trava e o custo de errar | p. 1 | § 2: releitura, aditivos e decisões baseadas em regras superadas | Coberto conceitualmente. Falta validar o processo com alguém da área e registrar impacto sem inventar métricas. |
| Construir um recorte funcional do cérebro | p. 1 | RF-04 a RF-06 e RF-10 | Coberto. Deve ser demonstrado com a camada de contexto sendo consumida pela IA. |
| Cruzar pelo menos duas entradas relevantes | p. 1 | Contrato e aditivo, RF-02 e RF-04 | Coberto. Não é necessário adicionar Slack, Drive ou e-mail para cumprir essa exigência. |
| Explicar como as entradas se relacionam | pp. 1–2 | § 6 e RF-04: empresa, contrato, versão, alteração e vigência | Coberto. Abrir um exemplo de relação durante a demo ou exibi-lo de forma simples. |
| Mostrar o efeito de uma mudança | pp. 1 e 3 | RF-06; AC-02 a AC-05 | Coberto. Registrar antes/depois de Alfa e a preservação dos outros nove resultados. |
| Permitir dados sintéticos | pp. 1 e 4 | § 14: conjunto sintético proposto | Compatível. Preparar os arquivos e identificar explicitamente a simulação. |
| Evitar invenção quando falta evidência | pp. 1–2 | RF-04, RF-10 e AC-08 | Coberto. Executar um caso de documento ausente ou conflito como evidência adicional. |
| Escolher implementação simples e adequada | p. 2 | § 12.2: arquitetura aberta | Compatível. AWS, grafo, MCP e outros serviços não são exigências do evento nem dão bônus por si mesmos. |

## 4. Cruzamento com COGFRA

O guia define COGFRA como checklist de construção, não como uma segunda rubrica de pontuação.

| Elemento | Pergunta do guia | Requisitos correspondentes | O que mostrar |
|---|---|---|---|
| Capture | De onde veio o dado e quando foi coletado? | § 6; RF-02; RF-04 | Identificador do documento, origem/inclusão, versão, página ou cláusula e trecho. |
| Organize | O que pertence ao mesmo cliente, contrato ou versão? | § 3.1; § 6; RF-02; RF-04; AC-07 | Aditivo A1 vinculado ao contrato de Alfa da empresa correta; não apenas ao nome do fornecedor. |
| Govern | Quem pode ler ou agir? | § 5; RF-05; RF-09; AC-09 e AC-10 | Advogado revisa; empresa vê conteúdo autorizado; alterações e fontes respeitam acesso. |
| Freshness | Qual regra vale neste caso e nesta data? | RF-04; RF-06; RF-07; AC-05 e AC-06 | Aditivo aplicável substitui a condição específica; minuta ou arquivo mais recente não vira regra vigente automaticamente. |
| Retrieve | A IA recebe somente o contexto aplicável e suas evidências? | § 5.2; RF-04; RF-10; § 12.2 | Contexto selecionado para a pergunta, evidências e exclusão de conteúdo de outra empresa ou inaplicável. |
| Agents | A IA consome a camada durante a execução? | RF-10; § 12.2; § 19, item 3 | Chamada efetiva ao modelo com o contexto pertinente e resposta com fonte; não apenas uma tabela preenchida manualmente. |

**Atenção especial a Govern:** a p. 2 orienta não levar senhas, dados sigilosos ou documentos de clientes para a demo. Recomenda-se um conjunto inteiramente sintético e uma sessão autorizada, sem exibir credenciais. A p. 4 admite dados públicos, sintéticos ou autorizados, mas isso não elimina a orientação de evitar conteúdo sigiloso na apresentação.

**Atenção especial a Agents:** o PRD já exige IA real. A evidência precisa mostrar o uso do contexto pela IA; uma resposta correta isolada não demonstra como o contexto foi selecionado.

## 5. As três trilhas

As trilhas podem ser combinadas, mas o guia não exige implementar todas.

| Trilha | Exemplo do guia | Relação com o produto | Conclusão |
|---|---|---|---|
| 1 — Revisão estruturada | Contratos + aditivos; renovação e aviso por fornecedor; mudança de 30 para 60 dias | É o caso central do PRD, RF-04 e RF-06, AC-01 a AC-05 | Aderência direta no escopo. Deve ser a trilha principal da apresentação. |
| 2 — Acervo aplicado a uma decisão | Política vigente + autorização interna + ID do cliente; autorização de outro cliente provoca revisão | O produto compartilha o princípio de contexto autorizado e específico por cliente | Aderência conceitual parcial. Não inclui política comercial e aprovação de exceção; não afirmar que reproduz o exemplo completo. |
| 3 — Contexto vivo | Cadastro de processo + movimentação; nova intimação muda a fila | O aditivo modifica contexto e gera reanálise e revisão | Aderência conceitual parcial. Não há integração de processos ou movimentações judiciais, nem necessidade de adicioná-la. |

Apresentação recomendada: trilha 1 como entrega; princípios de contexto atualizado e acervo autorizado como capacidades do cérebro. Isso preserva clareza e evita prometer fluxos de contencioso ou vendas.

## 6. Referências citadas pelo guia

| Referência | Como aparece no guia | Cruzamento com o PRD | Limite da comparação |
|---|---|---|---|
| Legora | p. 3: revisão em escala com fonte por achado | Tabela de contratos, extração estruturada, evidência por achado e revisão do advogado | É a referência mais diretamente alinhada ao caso escolhido. O guia não fornece uma lista completa de funcionalidades da plataforma. |
| Harvey Vault | p. 3: usar o acervo em tarefas jurídicas | Acervo por empresa, contexto autorizado e agente para perguntas sobre documentos e orientações registradas | O exemplo do guia envolve política e autorização comercial; nosso PRD não implementa esse fluxo. Não afirmar equivalência de produto. |
| Strattum | p. 2: recorte de Company Brain; p. 3: contexto de ferramentas diferentes em uma camada | Relações entre cliente, contrato, documento, vigência, evidência e atualização por aditivos | O princípio da camada de contexto está presente. O MVP não prevê múltiplos conectores externos, o que não impede cumprir o desafio. |
| MCP | p. 2: visão de arquitetura; também citado como um caminho possível para conectar IA | O PRD exige consumo efetivo de contexto, permitindo API, função ou outra integração | MCP é uma opção técnica, não requisito, plataforma concorrente ou escritório de advocacia. |

O guia também cita Sanfran iLAB como contexto institucional, HackaHub como referência de envio e Luma como programação. Esses nomes não são referências funcionais para comparar o CLM. Horário e rota de envio devem ser confirmados com a organização.

## 7. Critérios de pontuação

Os pesos abaixo são os pesos oficiais do guia, não notas atribuídas ao produto.

| Critério | Peso | Cobertura documental | Evidência ainda necessária |
|---|---:|---|---|
| Engenharia de contexto | 30 | Empresa/contrato/versão, aplicabilidade, vigência, permissões e evidências | Mostrar quais entradas foram selecionadas, como se relacionam e por que são aplicáveis à pergunta. |
| Funcionamento e correção | 25 | AC-01 a AC-08 e roteiro de mudança | Executar as duas rodadas, registrar resultados observados e comprovar atualização somente de Alfa. |
| Rastreabilidade e risco | 20 | Fontes, revisão, lacunas, isolamento, histórico | Abrir as fontes e mostrar um caso em que o sistema pede revisão, quando cabível. |
| Valor para a equipe | 15 | Dor da revisão manual e resultados esperados | Mostrar a tarefa que ficou mais simples e uma comparação observada com a revisão manual, sem prometer economia não medida. |
| Pitch e comunicação | 10 | PRD reconhece pitch e backup como entregas do evento | Produzir deck, ensaiar roteiro de quatro minutos e explicitar uma limitação real. |

Engenharia de contexto, funcionamento e rastreabilidade somam **75 dos 100 pontos**. O esforço de entrega deve priorizar essa prova.

O guia informa que a nota final é a média da banca; em empate, prevalecem contexto, funcionamento e depois rastreabilidade/risco. Não há base para estimar uma nota antes da execução e avaliação.

## 8. Entregas e checklist de aceite do evento

| Item | Guia | Situação no PRD/material analisado | Ação |
|---|---|---|---|
| Pitch deck | p. 4: entrega obrigatória | Mencionado, mas não produzido nem especificado em detalhe no PRD | Criar deck; quatro slides são sugestão do guia, não número obrigatório. |
| Demonstração funcional | p. 4: entrega obrigatória | Roteiro e critérios previstos | Executar a aplicação e coletar evidências. Mockup e organograma não substituem essa prova. |
| Dor real, usuário e consequência | p. 4 | Cobertos no texto | Validar narrativa com alguém da área e tornar o beneficiário explícito. |
| Duas entradas e vínculo com IA | p. 4 | Cobertos nos requisitos | Demonstrar contrato + aditivo e consumo da camada durante execução. |
| Duas rodadas com entrada, esperado, observado e fonte | p. 4 | Exigidas na seção 13 | Preencher registro real das rodadas; “esperado” não pode ser usado como “observado”. |
| Identificar o que foi simulado | p. 4 | Dados sintéticos propostos | Inserir identificação visível nos exemplos e na apresentação. |
| Limitação real | p. 4: sugestão para slide de evidência | Limites do produto descritos | Escolher uma limitação verificada na versão apresentada, por exemplo ausência de OCR, se isso se confirmar. |
| Quatro minutos de pitch + demo | p. 4 | Não transformado em roteiro cronometrado no PRD | Ensaiar com o tempo real de processamento e revisão. |
| Três minutos de perguntas | p. 4 | Não detalhado | Preparar respostas sobre vigência, vínculos, acesso, revisão e falhas. |
| Links acessíveis à banca | p. 4 | AWS prevista, mas acesso da banca não detalhado | Testar endereço, sessão autorizada e acesso às fontes, com dados sintéticos. |
| Vídeo de backup | p. 4: vídeo do protótipo em execução serve de backup | Mencionado, sem artefato | Gravar o fluxo real completo; não substituir por animação de telas. |
| Horário e rota de envio | p. 4: definidos pela organização | Não constam do PRD | Designar responsável e confirmar instruções do evento. |

O requisito do guia é acesso aos links, não necessariamente acesso anônimo. A forma de disponibilização à banca deve preservar as regras de autorização do produto.

## 9. Lacunas e riscos priorizados

### Prioridade 0 — Prova central do cérebro

1. **Executar a IA com contexto real de execução.** Definir provedor/modelo, preparar documentos e verificar a passagem de contexto.
2. **Produzir as duas rodadas.** Alfa em 30 dias; aditivo aplicável altera para 60; outros nove contratos preservados.
3. **Garantir evidência verificável.** Cada conclusão abre a versão e o trecho corretos.
4. **Designar quem valida o resultado jurídico.** O PRD mantém esse responsável em aberto.
5. **Verificar a transição de revisão/publicação.** O portal deve indicar pendência e depois a regra atualizada, sem resposta antiga apresentada como vigente.

### Prioridade 1 — Entrega e comunicação

1. Criar deck e roteiro cronometrado.
2. Medir uma comparação simples da tarefa manual versus revisão assistida.
3. Preparar acesso da banca, gravação de backup e submissão.
4. Identificar dados sintéticos e uma limitação real.

### Prioridade 2 — Organização da implementação

1. Explicitar a integração da IA já na fase 2 do plano do PRD, junto à análise e ao contexto. A fase 5 deve expandir o portal e a interação; não deve ser interpretada como o primeiro contato da aplicação com a IA.
2. Antecipar o caso vertical completo de renovação e aditivo antes de ampliar as demais cláusulas e telas.
3. Preservar as funcionalidades aprovadas do CLM como escopo de produto, mas limitar a apresentação ao fluxo que prova a dor escolhida.

Essas são recomendações de prioridade, não uma redução unilateral do MVP aprovado.

## 10. Ajustes documentais recomendados

| Ajuste | Onde registrar | Motivo |
|---|---|---|
| Papel do escritório e benefício para compras | PRD § 2 e pitch | Evitar mudança pouco explicada entre a dor de compras e a interface do advogado. |
| Critérios do evento separados do aceite do produto | Anexo de entrega do evento | O PRD tem 19 critérios de produto, mas o evento também exige comunicação e acesso. |
| Integração da IA desde a análise inicial | PRD § 17 | Evitar que o fluxo essencial seja adiado por telas e funcionalidades de gestão. |
| Registro preenchido das duas rodadas | Evidências da demo | Satisfazer entrada, esperado, observado e fonte em cada rodada. |
| Roteiro de quatro minutos e responsáveis por envio | Plano da apresentação | Fechar uma lacuna operacional que não é requisito de software. |
| Exibição clara de pendência e histórico | Demo, usando RF-05 e RF-06 já existentes | Evidenciar a governança aprovada sem tornar a demonstração longa ou confusa. |

Não é necessário adicionar integrações externas, MCP, pesquisa jurídica ou funcionalidades das outras trilhas para atender ao guia.

## 11. Roteiro de apresentação sugerido — 4 minutos

| Tempo | Conteúdo | Prova |
|---|---|---|
| 0:00–0:25 | Dor: compras precisa conferir dez contratos; o escritório revisa cláusulas dispersas | Usuário, tarefa e consequência claros. |
| 0:25–0:50 | Fluxo: contrato + aditivo → contexto → IA → tabela e resposta | Explicar vínculo, vigência e evidências. |
| 0:50–1:50 | Rodada 1: resultados iniciais e pergunta sobre Alfa | Alfa em 30 dias; fonte aberta; IA usando o contexto. |
| 1:50–3:10 | Rodada 2: inserir aditivo aplicável, revisar e publicar | Alfa em 60 dias; demais contratos preservados; nova fonte. |
| 3:10–3:40 | Mostrar resposta atualizada no portal e benefício observado | Mesma regra nas duas visões, sem reproduzir conclusão antiga. |
| 3:40–4:00 | Limitação real e encerramento | Informar o que foi simulado e o limite do sistema. |

O roteiro pressupõe latência e revisão compatíveis com o tempo. Deve ser ensaiado; não há desempenho comprovado nesta análise. Se a gravação for usada como backup, ela deve mostrar o sistema em execução e identificar claramente o que está sendo apresentado.

Sugestão de deck, conforme o guia:

1. Dor e consequência.
2. Solução e usuário.
3. Fontes, contexto e IA.
4. Evidência observada e limitação.

O CLM completo pode ser explicado como visão de produto. Cadastros, configurações e todas as categorias de cláusulas não precisam ocupar a apresentação principal.

## 12. Registro das duas rodadas

Modelo para preenchimento após execução. Nenhum resultado observado foi inventado ou marcado como aprovado.

| Campo | Rodada 1 | Rodada 2 |
|---|---|---|
| Entradas | Dez contratos e documentos inicialmente aplicáveis; sem o aditivo modificador A1 | Mesmo conjunto, com inclusão do aditivo A1 aplicável ao contrato Alfa |
| Alteração controlada | Nenhuma | Aviso de Alfa passa de 30 para 60 dias |
| Esperado | Alfa: 30 dias; regras dos demais contratos com suas fontes | Alfa: 60 dias após revisão/publicação; outros nove resultados iguais |
| Resultado observado | Pendente de execução | Pendente de execução |
| Fontes consultáveis | IDs, versões, páginas/cláusulas e trechos a registrar | Incluir A1 e o vínculo com o contrato Alfa |
| Consumo de contexto pela IA | Registrar pergunta, contexto pertinente e resposta | Repetir pergunta e registrar contexto atualizado e resposta |
| Revisão/publicação | Registrar versão publicada e autor | Registrar nova revisão e publicação |
| Comparação dos demais contratos | Registrar os nove resultados de referência | Comparar valores e fundamentos; ignorar apenas metadados de execução que não alterem os achados |
| Evidência visual | Captura ou gravação a coletar | Captura ou gravação a coletar |

Um caso negativo de aditivo ausente, minuta ou documento de outra empresa é uma evidência adicional útil. Não substitui as duas rodadas principais.

## 13. Condição de prontidão para o evento

Antes de afirmar que a entrega está pronta:

- [ ] Caso de uso e usuário explicados de forma consistente.
- [ ] Documentos de demonstração preparados e identificados como sintéticos, públicos ou autorizados, observando o cuidado com conteúdo sigiloso.
- [ ] Resultado esperado conferido por responsável designado.
- [ ] IA consumindo contexto durante a execução.
- [ ] Duas rodadas executadas e registradas.
- [ ] Fontes abertas e conferidas.
- [ ] Alteração restrita ao contrato afetado.
- [ ] Pendência e publicação tratadas sem apresentar informação antiga como vigente.
- [ ] Benefício observado e limitação real explicitados.
- [ ] Deck concluído.
- [ ] Apresentação ensaiada em quatro minutos.
- [ ] Acesso da banca testado.
- [ ] Backup do protótipo funcionando disponível.
- [ ] Horário e rota de submissão confirmados.

**Conclusão de aderência:** o PRD oferece uma base adequada para a trilha 1 e incorpora os princípios de contexto das referências citadas. A prontidão para o evento depende da execução verificável, do pacote de apresentação e das pendências operacionais; documentação por si só não comprova pontuação.
