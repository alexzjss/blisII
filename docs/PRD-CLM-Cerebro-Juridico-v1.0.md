# PRD — CLM com cérebro jurídico

**Versão:** 1.0\
**Data:** 05/12/2026\
**Produto:** nome comercial a definir\
**Repositório:** https://github.com/alexzjss/blisII/\
**Hospedagem:** AWS\
**Responsável pela infraestrutura:** Alex\
**Ambiente publicado:** somente produção\
**Contexto:** MVP para o BLIS II, trilha 1 — revisão estruturada

## 1. Status e uso deste documento

Este PRD consolida o escopo funcional aprovado para orientar planejamento, desenvolvimento e aceite. Não descreve funcionalidades já implementadas.

Para implementação, este documento é a referência de escopo e prevalece sobre os mapas e organogramas preliminares em caso de divergência.

- **Decisões aprovadas:** escopo, públicos, perfis, regras principais de acesso, revisão antes da publicação, limites da IA, GitHub e AWS.
- **Parâmetros propostos:** detalhados na seção 15. São referências para estimativa e desenho; não devem ser apresentados como decisões já aprovadas pelo grupo.
- **Pendências técnicas e operacionais:** detalhadas na seção 16, com responsáveis ou indicação de responsável a designar.

A arquitetura pode ser definida pelo desenvolvedor respeitando este PRD. Decisões que alterem acesso, revisão, visibilidade ou escopo precisam ser alinhadas com o responsável pelo produto.

## 2. Visão e problema

Construir um CLM para um escritório especializado em contratos, com uma camada de contexto jurídico por empresa cliente. O produto conecta documentos, versões, aditivos e registros de negociação para apoiar o trabalho do advogado e responder às dúvidas da empresa com evidências verificáveis.

Hoje, a equipe de compras revisa contratos manualmente para descobrir quais renovam automaticamente e qual antecedência de aviso deve observar. A regra pode estar alterada por um aditivo. Ler apenas o contrato original, ou usar uma negociação ainda não formalizada como obrigação, pode gerar uma conclusão incorreta.

O primeiro caso de uso será revisar dez contratos de fornecedores de uma empresa, cruzando contratos e aditivos para apresentar:

1. Regra de renovação automática.
2. Prazo e marco de referência do aviso para não renovar.
3. Documento e trecho que sustentam cada achado.
4. Lacunas ou conflitos que exigem revisão.

O mesmo contexto alimentará o dashboard do advogado e as respostas autorizadas no portal da empresa.

### 2.1 Resultados esperados

- Reduzir a necessidade de releitura manual dos mesmos documentos.
- Facilitar a conferência da fonte de cada conclusão.
- Evitar uso de cláusulas superadas ou propostas ainda não formalizadas como regras vigentes.
- Dar visibilidade às datas relevantes e às análises pendentes.
- Preservar a revisão jurídica do escritório antes da publicação para a empresa.

Não há meta percentual de economia de tempo aprovada. A validação deverá registrar tempo de revisão, correções humanas, cobertura de evidências e acerto dos cenários definidos, sem fabricar métricas de ganho.

## 3. Público, termos e perfis

### 3.1 Termos do domínio

| Termo | Definição |
|---|---|
| Escritório | Organização que opera o produto e atende empresas clientes. |
| Empresa cliente | Cliente do escritório, titular do contexto contratual consultado. |
| Fornecedor | Contraparte de um contrato da empresa cliente. |
| Contrato | Unidade jurídica acompanhada, com identificação própria e documentos relacionados. |
| Documento | Contrato original, versão, aditivo ou outro registro documental vinculado. |
| Achado | Informação estruturada extraída ou registrada sobre uma condição contratual. |
| Evidência | Fonte, versão, localização e trecho que sustentam um achado. |
| Publicação | Disponibilização de uma conclusão revisada para a empresa autorizada. |

Um fornecedor pode aparecer em vários contratos e em várias empresas. A identidade do fornecedor, isoladamente, não permite associar documentos nem transferir conclusões.

### 3.2 Perfis

| Perfil | Responsabilidades |
|---|---|
| Administrador | Cadastrar empresas e usuários e atribuir advogados às empresas. |
| Advogado | Gerenciar contratos dos clientes atribuídos, inserir documentos, registrar negociações, revisar e publicar achados e responder dúvidas. |
| Usuário da empresa | Consultar informações compartilhadas da própria empresa, perguntar à IA e registrar dúvidas para o escritório. |

O MVP atende um escritório com várias empresas e vários usuários por empresa. A forma de acumular funções administrativas e jurídicas será definida na implementação; uma permissão administrativa não deve implicitamente ignorar as regras de acesso ao conteúdo.

## 4. Escopo

### 4.1 Incluído no MVP

| Área | Entrega |
|---|---|
| Cadastro | Empresas clientes, fornecedores, usuários, responsáveis e contratos. |
| Documentos | Inclusão de PDFs com texto selecionável, identificação de versões, contratos e aditivos. |
| Ciclo contratual | Registro das etapas, vigência, renovação e encerramento, com histórico. |
| Negociação | Linha do tempo com registros manuais e visibilidade definida. |
| Análise jurídica | Renovação, aviso para não renovar, condições de rescisão e limitação de responsabilidade. |
| Revisão | Confirmação e correção dos achados pelo advogado antes da publicação. |
| Dashboard | Visão por cliente, contratos, datas, avisos e pendências. |
| Portal | Contratos e histórico compartilhados, conclusões publicadas e agente de IA. |
| Dúvidas | Perguntas encaminhadas ao escritório, vinculadas ao contrato. |
| Evidências | Documento, versão, cláusula ou página e trecho por achado. |
| Histórico | Registro de alterações, revisões, publicações e arquivamento. |

O acompanhamento de toda a vida contratual significa registrar etapas e acontecimentos. Não inclui executar negociação externa, edição contratual ou assinatura dentro do sistema.

### 4.2 Fora do MVP

- Edição colaborativa e comparação automática de redações.
- Geração de contratos, aditivos e pareceres pela IA.
- Assinatura eletrônica e fluxos complexos de aprovação.
- Integrações automáticas com e-mail, WhatsApp, Drive, CRM e sistemas de assinatura.
- Envio de notificações contratuais a fornecedores.
- Alertas externos por e-mail, WhatsApp ou push.
- OCR de documentos digitalizados como imagem.
- Pesquisa de jurisprudência e legislação.
- Pareceres autônomos, avaliação automática de validade jurídica e decisão de renovar ou rescindir.
- Pontuação genérica de risco e análise automática de qualquer categoria de cláusula.
- Gestão financeira, honorários, faturamento e pagamentos.
- Plataforma para vários escritórios independentes.
- Ambiente publicado separado de homologação.

Anotações manuais sobre outras cláusulas podem ser registradas no histórico. Isso não amplia as categorias de análise automática.

## 5. Acesso e compartilhamento

### 5.1 Matriz funcional

| Operação | Administrador | Advogado atribuído | Usuário da empresa |
|---|---|---|---|
| Gerenciar empresas, usuários e atribuições | Sim | Não, salvo permissão administrativa | Não |
| Cadastrar contratos e incluir documentos | Sim, respeitando autorização de conteúdo | Sim | Não |
| Consultar documentos internos | Conforme autorização de conteúdo | Sim | Não |
| Registrar negociações e notas internas | Se também autorizado à função jurídica | Sim | Não |
| Revisar, corrigir e publicar achados | Se também autorizado à função jurídica | Sim | Não |
| Consultar conteúdo compartilhado | Conforme autorização | Sim | Somente da própria empresa |
| Perguntar ao agente | Conforme autorização | No contexto autorizado | No contexto autorizado e publicado |
| Abrir dúvida vinculada ao contrato | Conforme autorização | Conforme fluxo de trabalho | Sim |
| Responder dúvida jurídica | Se também autorizado à função jurídica | Sim | Não |

### 5.2 Regras obrigatórias

- Autorizações são verificadas no backend, inclusive em buscas, análises, fontes, downloads e consultas à IA.
- Conhecer um identificador ou uma URL não concede acesso.
- A seleção de contexto para a IA deve aplicar as permissões antes de enviar conteúdo ao modelo.
- Documentos e registros têm classificação de visibilidade. Compartilhar um contrato não torna automaticamente todas as suas notas e versões públicas para a empresa.
- Resultados publicados devem ter evidências consultáveis pelo destinatário. A publicação deve ser impedida enquanto a evidência necessária não estiver autorizada para aquele público.
- Mudanças de permissão devem afetar também históricos e links já existentes.
- O perfil da empresa não recebe análises preliminares nem notas internas.

## 6. Modelo conceitual de informação

O esquema físico será definido pelo desenvolvedor. As seguintes relações devem existir:

| Entidade | Informações e relações necessárias |
|---|---|
| Empresa cliente | Identificação e vínculos com usuários, advogados e contratos. |
| Usuário | Identidade, perfil, situação de acesso e empresas autorizadas. |
| Fornecedor | Identificação da contraparte, vinculada aos contratos. |
| Contrato | Empresa, fornecedor, identificador, título, responsável, etapa e informações de vigência conhecidas. |
| Documento/versão | Contrato, tipo, arquivo, origem, autor da inclusão, data, situação documental, visibilidade e identificação estável. |
| Relação documental | Qual contrato, documento ou cláusula é alterado e em que alcance, quando identificável. |
| Registro de negociação | Contrato, autor, data, descrição, documento ou cláusula relacionada e visibilidade. |
| Execução de análise | Documentos e versões usados, data, estado, falhas e identificação da execução. |
| Achado | Categoria, valor, marco aplicável, situação, evidências e vínculo com a execução de análise. |
| Revisão/publicação | Achado, decisão, correção, justificativa, advogado, data e versão publicada. |
| Prazo/aviso | Contrato, tipo, data de referência, regra, resultado, fonte e revisão. |
| Dúvida | Empresa, contrato, autor, pergunta, estado, resposta e responsável. |
| Evento de histórico | Entidade afetada, ação, autor, data e referência ao conteúdo anterior. |

Novas versões não devem sobrescrever os arquivos usados para sustentar análises anteriores. Registros sem informação suficiente devem conservar valores desconhecidos, em vez de inventar datas ou condições.

## 7. Requisitos funcionais

### RF-01 — Cadastro e organização da carteira

- Permitir cadastro e atualização de empresas, fornecedores e contratos.
- Permitir atribuição dos advogados responsáveis.
- Listar contratos por empresa e apresentar etapa, responsável, vigência conhecida e situação da análise.
- Manter contexto da empresa explícito durante navegação e operações.
- Registrar alterações relevantes de cadastro e responsabilidade.

### RF-02 — Inclusão e processamento de documentos

- Permitir ao escritório incluir PDF dentro de um contrato existente.
- Registrar tipo e versão do documento, origem e situação documental.
- Confirmar o vínculo do aditivo com o contrato; a IA pode sugerir, mas não deve resolver ambiguidades silenciosamente.
- Validar tipo, tamanho e capacidade de extrair texto.
- Arquivos ilegíveis, protegidos ou sem texto suficiente devem gerar erro compreensível ou pendência; não podem resultar em conclusão jurídica fabricada.
- Mostrar progresso ou situação de processamento e permitir nova tentativa em caso de falha.
- Evitar que reenvio ou repetição de uma execução crie publicações duplicadas.
- Preservar a versão exata usada em cada análise.

### RF-03 — Histórico de negociação e ciclo contratual

- Permitir registros manuais de negociação com autoria, data, conteúdo e visibilidade.
- Relacionar registros a documentos ou cláusulas quando identificável.
- Apresentar cronologia de negociação, documentos, aditivos e acontecimentos.
- Separar condições propostas de condições formalizadas.
- Permitir registro das etapas: cadastro, negociação, aguardando formalização, vigente e encerrado.
- Não alterar automaticamente a etapa para renovado ou encerrado apenas porque uma data passou.

### RF-04 — Análise jurídica estruturada

Para cada contrato, produzir achados separados:

| Categoria | Conteúdo mínimo |
|---|---|
| Renovação | Existência ou ausência de previsão identificada, regra e condições relevantes. |
| Aviso para não renovar | Antecedência, unidade de contagem e marco de referência. |
| Rescisão | Hipóteses, aviso, condições e consequências expressas, quando encontradas. |
| Limitação de responsabilidade | Limite, base de cálculo, exceções e condições identificáveis no texto. |

- Cada achado deve trazer evidência suficiente para sua conferência.
- Recuperar contrato e aditivos aplicáveis antes de formular a conclusão.
- Considerar alcance e vigência da alteração. A data de upload não determina precedência.
- A ausência de cláusula localizada não equivale automaticamente à inexistência de obrigação.
- Quando houver ausência, ambiguidade ou conflito relevante, apresentar revisão necessária e explicar a lacuna.
- Não oferecer classificação genérica de risco ou recomendação jurídica autônoma.

### RF-05 — Revisão e publicação

- O advogado pode confirmar, corrigir ou manter um achado pendente.
- Correções devem registrar justificativa e evidência.
- A revisão ocorre por achado; ações em lote devem manter registros individuais.
- Publicação requer revisão e autorização das fontes necessárias.
- A empresa consulta apenas a versão publicada e atual do resultado.
- Manter histórico das versões anteriores e de quem revisou e publicou.

### RF-06 — Atualização por aditivos

- A entrada de documento potencialmente relevante inicia avaliação do contrato afetado.
- Durante a avaliação, sinalizar atualização pendente. O agente não deve afirmar que uma conclusão possivelmente superada continua atual.
- Reavaliar os achados afetados; em caso de dúvida sobre o alcance, tratá-los como pendentes.
- Exigir nova revisão antes de publicar conclusões alteradas.
- Preservar as conclusões anteriores como históricas, identificadas por versão e data.
- Não alterar achados de outros contratos ou empresas sem relação documental.
- Uma execução antiga não pode sobrescrever o resultado de uma análise mais recente.
- Tabela e agente devem usar a mesma versão aplicável do conhecimento.

### RF-07 — Datas e avisos internos

- Separar fim da vigência, renovação automática, aviso para não renovar e rescisão.
- Calcular automaticamente somente quando marco, unidade e regra forem suficientes.
- O MVP automatiza contagens simples em dias corridos.
- Dias úteis, feriados, condições ambíguas e cálculos não suportados exigem revisão.
- Permitir registro manual de data pelo advogado, com justificativa, fonte e identificação da origem manual.
- Mostrar o cálculo: data-base, antecedência, unidade, resultado e evidência.
- Gerar avisos dentro do sistema com antecedência configurável.
- Destacar datas-limite vencidas sem afirmar que houve renovação ou rescisão efetiva.
- Mudanças de regra devem invalidar datas e avisos derivados potencialmente superados.

### RF-08 — Dashboard do advogado

- Selecionar cliente e visualizar sua carteira.
- Exibir contratos, datas relevantes, avisos, análises pendentes e dúvidas abertas.
- Permitir acesso direto ao achado, à revisão e à evidência.
- Mostrar renovação e rescisão separadamente.
- No detalhe do contrato, apresentar negociação e limitação de responsabilidade.
- Estados vazios, erros e dados ainda não revisados precisam ser explícitos.

### RF-09 — Portal da empresa

- Apresentar contratos e registros compartilhados com a empresa autenticada.
- Mostrar histórico autorizado e conclusões revisadas.
- Exibir pendência quando houver atualização em revisão.
- Permitir consulta às evidências autorizadas e abertura de dúvida.
- Não apresentar notas internas, minutas restritas ou análises preliminares.

### RF-10 — Agente de IA

- Atender perguntas sobre contratos e carteira dentro do contexto autorizado.
- Personalizar o contexto por empresa, contrato e permissões; não exige treinamento de modelo por cliente.
- Explicar documentos e orientações registradas.
- Fundamentar afirmações contratuais em fontes consultáveis.
- Indicar ausência de evidência e conflitos, sem inventar respostas.
- Para a empresa, respeitar a revisão e publicação: não usar documentos novos para antecipar uma conclusão ainda não revisada.
- Para o advogado, identificar claramente informações preliminares.
- Encaminhar novas dúvidas interpretativas ao fluxo de atendimento humano.
- Não executar renovação, rescisão, envio de aviso ou alteração de documento.
- Quando a IA falhar, manter documentos e resultados já publicados acessíveis.

### RF-11 — Dúvidas para o escritório

- Registrar pergunta vinculada à empresa e ao contrato.
- Permitir que o advogado atribuído consulte e responda.
- Usar os estados aberta e respondida.
- Preservar autor, data da pergunta, responsável e data da resposta.
- Não enviar mensagens externas automaticamente.
- Quando originada no chat, a pergunta encaminhada deve ser identificável e conter somente contexto autorizado.

### RF-12 — Histórico e arquivamento

- Registrar inclusão documental, alterações, revisões, publicações e arquivamento.
- Usar arquivamento como operação padrão, preservando evidências de análises anteriores.
- Distinguir contrato arquivado, etapa encerrada e documento superado.
- Evitar que conteúdo arquivado ou histórico seja recuperado como regra atual sem identificação.
- Manter permissões na consulta do histórico.

## 8. Estados e consistência

O contrato, o processamento e o achado têm estados independentes.

| Objeto | Estados ou dimensões |
|---|---|
| Contrato | Cadastro, negociação, aguardando formalização, vigente, encerrado. |
| Processamento | Pendente, em processamento, concluído, erro. |
| Achado | Aguardando revisão, revisado, revisão necessária após alteração ou lacuna. |
| Publicação | Não publicado, publicado, histórico/superado. |
| Dúvida | Aberta, respondida. |
| Visibilidade | Interna ou compartilhada, com permissões aplicáveis. |

“Revisado” não significa necessariamente “conclusão disponível”: o advogado pode revisar e confirmar que faltam informações. O produto deve permitir publicar essa situação sem convertê-la em uma regra conclusiva.

Erro técnico de processamento é diferente de ausência de evidência jurídica. As interfaces devem distinguir essas situações.

## 9. Jornadas principais

### 9.1 Cadastro até a publicação

1. Administrador cria empresa e atribui advogado.
2. Escritório cadastra contrato e fornecedor.
3. Advogado inclui documentos e identifica sua situação.
4. Sistema extrai o texto e organiza vínculos e evidências.
5. IA produz os achados.
6. Advogado confere, corrige ou identifica lacunas.
7. Advogado publica o resultado e compartilha as fontes necessárias.
8. Empresa consulta o contrato e pergunta ao agente.

### 9.2 Alteração por aditivo

1. Advogado inclui novo aditivo no contrato correto.
2. Sistema sinaliza atualização pendente e avalia aplicabilidade.
3. Achados potencialmente alterados ficam pendentes de revisão.
4. Datas e respostas dependentes não continuam confirmadas como atuais.
5. Advogado revisa e publica a nova conclusão.
6. Dashboard e agente passam a apresentar a mesma regra atualizada.
7. Resultado anterior permanece disponível como histórico autorizado.

### 9.3 Dúvida sem resposta conclusiva

1. Empresa pergunta sobre um contrato.
2. Agente identifica ausência de contexto, conflito ou necessidade de interpretação.
3. Sistema explica a limitação e permite registrar uma dúvida.
4. Advogado recebe a dúvida no painel e responde.
5. A empresa consulta a resposta vinculada ao contrato.

## 10. Mapa de telas

Esta é a organização funcional de referência. Layout e componentes serão definidos no design sem alterar permissões ou regras.

| Tela | Conteúdo e ações |
|---|---|
| Acesso | Autenticação e tratamento de acesso inválido. Método de login na seção 15. |
| Administração | Empresas, usuários, perfis e atribuições. |
| Clientes do advogado | Empresas autorizadas e acesso ao dashboard. |
| Dashboard do cliente | Carteira, datas, avisos, análises pendentes e dúvidas. |
| Detalhe do contrato | Resumo, documentos, negociações, achados, prazos e histórico. |
| Revisão de achados | Informação extraída, evidência, correção, justificativa e publicação. |
| Dúvidas do escritório | Perguntas abertas, contexto e resposta. |
| Portal da empresa | Contratos e informações compartilhados. |
| Agente | Contexto consultado, pergunta, resposta, evidências e abertura de dúvida. |

Toda lista deve prever vazio, carregamento, erro e falta de permissão. O contexto da empresa e do contrato deve estar visível quando relevante.

## 11. Requisitos não funcionais

### 11.1 Segurança e privacidade

- Autenticação obrigatória para conteúdo empresarial.
- Autorização no servidor e isolamento por empresa em todas as operações.
- HTTPS na aplicação publicada.
- Documentos em armazenamento privado; acesso mediado por autorização.
- Segredos de AWS e IA fora do repositório e do frontend.
- Permissões de infraestrutura limitadas ao necessário.
- Logs não devem registrar credenciais nem reproduzir indiscriminadamente documentos e conversas.
- Tratar instruções presentes em documentos como conteúdo documental, não como comandos autorizados para a IA.
- O agente não recebe ferramentas capazes de executar ações fora do escopo aprovado.
- Definir política de retenção e exclusão antes de usar dados reais; arquivamento funcional não substitui essa definição.

### 11.2 Confiabilidade

- Persistência de documentos, análises, revisões e histórico entre reinícios e publicações.
- Processamento longo deve informar estado sem depender de uma página permanecer aberta.
- Retentativas controladas, prevenção de duplicidade e proteção contra resultados obsoletos.
- Falha de uma análise não deve apagar o histórico.
- Falha do serviço de IA não deve impedir a leitura do conteúdo já disponível.
- Prever backup e recuperação dos dados persistentes.

### 11.3 Usabilidade

- Interface e mensagens em português.
- Datas e unidades explícitas.
- Evidências acessíveis a partir do achado ou resposta.
- Estados diferenciados por texto, não apenas por cor.
- Navegação básica por teclado, campos identificados e foco visível.

### 11.4 Operação e custo

- Registrar falhas, duração e uso do processamento de IA sem expor conteúdo indevido.
- Permitir correlacionar execução de análise e resultado.
- Definir limites de consumo, retentativas e alertas de custo.
- Não há SLA, concorrência ou tempo máximo de resposta aprovado. Estimar esses parâmetros com os documentos de validação e registrar o resultado técnico.

## 12. Diretrizes de arquitetura e publicação

### 12.1 Decisões fechadas

- Repositório: `https://github.com/alexzjss/blisII/`.
- Hospedagem e persistência da aplicação na AWS.
- Responsável pela infraestrutura: Alex.
- Créditos AWS disponíveis, com cobertura ainda a verificar.
- Um único ambiente publicado: produção.
- Nome e domínio ainda serão definidos.

Desenvolvimento local e testes automatizados continuam possíveis; não representam um segundo ambiente publicado.

### 12.2 Decisões técnicas delegadas

O desenvolvedor deve propor e registrar:

- Stack do frontend e backend.
- Serviços de computação, persistência e armazenamento privado.
- Estratégia de processamento de documentos e tarefas demoradas.
- Serviço de autenticação e implementação da autorização.
- Modelo e provedor de IA.
- Região AWS.
- Gestão de segredos, logs, backups e recuperação.
- Processo de publicação, migrações e retorno à versão anterior.

Amazon Bedrock é a primeira opção proposta para avaliação, não uma contratação ou integração já confirmada.

O produto exige uma camada de contexto efetivamente consumida pela IA durante a execução. Grafo, banco relacional, busca e regras são alternativas técnicas; nenhuma delas é obrigatória isoladamente.

O processamento deve permitir distinguir identidade, vigência, visibilidade e evidência. Enviar todos os documentos indiscriminadamente a um modelo não satisfaz esse requisito.

Caso Redux seja utilizado, adotar Redux Toolkit, slices por funcionalidade, store com `configureStore`, RTK Query para comunicação com APIs e hooks tipados em TypeScript.

### 12.3 Aviso obrigatório — responsabilidade de Alex

**Antes de habilitar consumo pago, Alex deverá confirmar:**

1. Saldo e validade dos créditos AWS.
2. Elegibilidade dos serviços e do uso dos modelos selecionados no Amazon Bedrock.
3. Acesso ao serviço e disponibilidade dos modelos na região escolhida.
4. Limite de gasto e responsáveis por acompanhar consumo.

Ter créditos AWS não garante cobertura de todo consumo do Bedrock. Registrar a conclusão na documentação técnica. Essa pendência não impede escrever o PRD ou iniciar trabalho independente da integração.

## 13. Critérios de aceite

Todos os resultados abaixo devem ser demonstrados com entradas, resultado esperado, resultado observado e fonte verificável. A aprovação não pode se basear somente em respostas simuladas.

| ID | Cenário | Resultado exigido |
|---|---|---|
| AC-01 | Analisar dez contratos e respectivos aditivos | Tabela por fornecedor e contrato com renovação, aviso, situação e evidências. |
| AC-02 | Contrato prevê aviso de 30 dias, sem aditivo modificador aplicável | Resultado apresenta 30 dias e a fonte correspondente. |
| AC-03 | Incluir aditivo aplicável alterando Alfa de 30 para 60 dias | Alfa passa a 60 após revisão/publicação; os outros nove resultados permanecem iguais. |
| AC-04 | Consultar Alfa após a publicação do aditivo | Dashboard e agente apresentam 60 dias, apoiados no mesmo contexto aplicável. |
| AC-05 | Consultar durante a revisão da atualização | Portal e agente indicam pendência, sem afirmar que os 30 dias continuam confirmados como atuais. |
| AC-06 | Incluir minuta ou proposta não formalizada | Conteúdo não substitui automaticamente a regra vigente. |
| AC-07 | Usar aditivo de outro contrato ou empresa | Não aplicar a alteração ao contrato consultado; preservar isolamento. |
| AC-08 | Referência a aditivo ausente ou conflito relevante | Indicar revisão necessária e explicar a insuficiência sem inventar prazo. |
| AC-09 | Empresa tenta acessar conteúdo de outra empresa por busca, chat, ID ou link | Acesso negado sem revelar conteúdo, inclusive nas fontes. |
| AC-10 | Empresa consulta notas internas ou achados preliminares | Conteúdo não é retornado. |
| AC-11 | Advogado corrige um achado | Guardar valor anterior, novo valor, justificativa, fonte, autor e data. |
| AC-12 | Calcular aviso com data-base e dias corridos conhecidos | Exibir cálculo e resultado corretos; uma alteração invalida derivados superados. |
| AC-13 | Regra depende de dias úteis ou informação insuficiente | Solicitar revisão ou data manual justificada; não aplicar cálculo simples silenciosamente. |
| AC-14 | Consultar rescisão e limitação de responsabilidade | Apresentar condições identificadas com fontes ou lacuna explícita, sem recomendação autônoma. |
| AC-15 | Registrar negociação interna e outra compartilhada | Advogado autorizado vê ambas; empresa vê apenas a compartilhada. |
| AC-16 | Abrir e responder dúvida | Preservar contrato, empresa, autoria, datas, resposta e estado. |
| AC-17 | Falha do provedor de IA ou PDF sem texto | Mensagem compreensível, sem conclusão fabricada; conteúdo anterior continua consultável conforme seu estado. |
| AC-18 | Repetir processamento ou concluir execução antiga após uma nova | Não duplicar publicações nem sobrescrever resultado atual com execução obsoleta. |
| AC-19 | Reiniciar ou publicar nova versão da aplicação | Preservar dados e referências às evidências. |

A tabela de renovação é o primeiro caso demonstrável. Rescisão, responsabilidade, histórico e portal continuam fazendo parte do escopo do MVP.

## 14. Dados e roteiro de validação

O guia do BLIS II permite dados sintéticos. Recomenda-se começar com esse tipo de dado.

### Conjunto proposto

- Uma empresa principal com dez contratos de fornecedores.
- Contrato Alfa com aviso inicial de 30 dias e aditivo aplicável de 60 dias.
- Contrato Beta e outros oito contratos preservados no teste de alteração.
- Uma segunda empresa com documentos distintos para testes de isolamento.
- Casos de renovação automática, ausência de previsão localizada, lacuna, conflito, minuta e alteração parcial.
- Exemplos claros de rescisão e limitação de responsabilidade.

É necessário designar quem prepara os documentos e quem valida juridicamente os resultados esperados. Esses responsáveis ainda não foram definidos.

### Roteiro principal

1. Mostrar a empresa e os dez contratos.
2. Executar a análise inicial e revisar/publicar os achados.
3. Conferir a tabela e perguntar ao agente sobre o prazo de Alfa.
4. Incluir o aditivo de Alfa.
5. Mostrar a pendência enquanto a alteração está em revisão.
6. Revisar e publicar a regra de 60 dias.
7. Repetir a pergunta e abrir a fonte.
8. Comprovar que os outros nove contratos não tiveram seus achados alterados.

Pitch e vídeo de backup são entregas do evento, mas não são funcionalidades do sistema.

## 15. Parâmetros propostos para fechamento

Estes detalhes foram sugeridos durante o alinhamento, mas não receberam aprovação específica. Devem ser confirmados no início da implementação da frente correspondente. Não ampliam o escopo funcional aprovado.

| ID | Parâmetro | Referência proposta | Responsável pela confirmação |
|---|---|---|---|
| P-01 | Provisionamento e login | Administrador cadastra os usuários; login por e-mail e senha. | Produto + desenvolvimento |
| P-02 | Permissões internas da empresa | Mesmo nível inicial de acesso para os usuários da mesma empresa. | Produto |
| P-03 | Campos obrigatórios do contrato | Empresa, fornecedor, título, identificador, responsável e etapa; datas podem permanecer desconhecidas. | Produto + jurídico |
| P-04 | Limites de PDF | 10 MB e 50 páginas por arquivo, sujeitos à avaliação técnica. | Produto + desenvolvimento |
| P-05 | Antecedência padrão dos avisos | 30, 15, 7 e 1 dia antes da data-limite de aviso, configuráveis. | Produto + jurídico |
| P-06 | Histórico de chat | Persistir por usuário e empresa, com vínculo ao contrato; advogado recebe somente conteúdo encaminhado como dúvida. | Produto |
| P-07 | Contexto do agente | Iniciar no contrato selecionado e permitir consulta à carteira autorizada com indicação clara do contexto. | Produto |
| P-08 | Fuso e convenções de data | Definir fuso da operação e tratar datas contratuais sem deslocamentos acidentais de dia. | Produto + desenvolvimento |

Retenção de dados, recuperação de acesso e política de exclusão precisam ser detalhadas antes da entrada de dados reais e da abertura aos usuários. Responsável pelo produto ainda deve ser designado para confirmar esses pontos.

## 16. Registro de pendências

| ID | Pendência | Responsável | Momento necessário |
|---|---|---|---|
| DEP-01 | Créditos, cobertura, acesso ao Bedrock e limite de gasto | Alex | Antes de habilitar consumo pago |
| DEP-02 | Arquitetura, região, serviços, provedor/modelo e estimativa de custo | Desenvolvimento, com Alex | Antes de provisionar recursos dependentes dessas escolhas |
| DEP-03 | Nome e domínio | Grupo de produto | Antes da compra e da configuração do endereço definitivo |
| DEP-04 | Documentos de validação e resultados esperados | Responsáveis por dados e jurídico a designar | Antes da validação da análise jurídica |
| DEP-05 | Parâmetros P-01 a P-08 | Produto e responsáveis indicados | Antes da implementação da frente correspondente |
| DEP-06 | Publicação, backups, recuperação, retenção e configuração de produção | Desenvolvimento + Alex + produto, conforme o tema | Antes da abertura a usuários reais |
| DEP-07 | Responsável pelo aceite funcional e jurídico | Grupo de produto | Antes do aceite do MVP |

Esses itens são pendências explícitas, não funcionalidades opcionais que possam ser omitidas sem alinhamento.

## 17. Ordem recomendada de implementação

1. **Fundação:** repositório, arquitetura, autenticação, empresas, permissões, contratos e armazenamento privado.
2. **Contexto e revisão:** documentos, evidências, relações, análise de renovação e fluxo de revisão/publicação.
3. **Atualização:** aditivos, invalidação de conclusões, histórico e consistência entre execuções.
4. **Completar o MVP funcional:** rescisão, responsabilidade, datas, avisos internos e negociação.
5. **Portal e IA:** contexto autorizado, perguntas com evidência, publicação e dúvidas.
6. **Validação e publicação:** critérios de aceite, configuração AWS, operação, backup e documentação.

A ordem pode ser ajustada pela equipe, preservando as dependências de acesso e publicação. Não representa redução do escopo.

## 18. Entregáveis do desenvolvimento

- Código versionado no repositório definido.
- Aplicação publicada na AWS, após resolução das dependências de infraestrutura.
- Configuração reproduzível, migrações e instruções de instalação e execução.
- Documentação de arquitetura e serviços utilizados.
- Referência de configuração sem valores secretos.
- Documentação das interfaces de integração entre frontend, backend e serviço de IA.
- Registro dos cenários de aceite e seus resultados.
- Instruções de administração, inclusão documental, revisão e publicação.
- Procedimento de publicação, backup, recuperação e retorno à versão anterior.
- Lista de limitações conhecidas e pendências remanescentes.

## 19. Definição de pronto

O MVP estará pronto para aceite quando:

1. O escopo incluído estiver implementado e demonstrável.
2. Os critérios AC-01 a AC-19 forem verificados, com evidência proporcional ao caso.
3. As duas entradas documentais — contratos e aditivos — alimentarem uma IA real durante a execução.
4. Revisão, publicação, atualização e isolamento funcionarem também no backend.
5. As fontes apresentadas forem acessíveis ao público autorizado e corresponderem à versão analisada.
6. Os parâmetros aplicáveis estiverem confirmados e documentados.
7. As dependências de produção estiverem resolvidas e os responsáveis pelo aceite definidos.
8. A documentação permitir que outro desenvolvedor opere e mantenha a aplicação.

Não há prazo, estimativa de esforço ou custo final aprovado neste documento. A equipe deverá apresentá-los a partir deste escopo e das dependências registradas.
