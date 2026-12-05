# Klaus — direcionamento visual e funcional

## Referências e precedência

- **Referência visual:** `klaus-painel.html`, fornecido pelo usuário.
- **Referência funcional:** PRD do CLM com cérebro jurídico v1.0.
- **Implementação navegável:** esta pasta, executada por `npm start`.
- **Tokens reutilizáveis:** `design-tokens.json` e variáveis CSS em `styles.css`.

Este documento substitui a direção visual anterior do protótipo Nexo. Não altera as regras de revisão, publicação, acesso, compartilhamento ou escopo aprovadas no PRD. Nome comercial e domínio permanecem sujeitos à definição do grupo.

## 1. Tradução do mockup para a aplicação

| Elemento do mockup | Aplicação na plataforma |
|---|---|
| Fundo bege e navegação preta flutuante | Mantidos em todas as áreas, com navegação arredondada e contexto do usuário. |
| Símbolo e nome Klaus | Aplicados à navegação, favicon e assistente. Símbolo extraído da referência do usuário. |
| Tipografia Sora | Arquivo local, pesos variáveis, sem requisição ao Google Fonts durante a navegação. |
| Hero preto com arcos vinho | Mantido no início; texto e chamadas variam conforme o perfil e as pendências. |
| Revisões da semana | Calculadas dos eventos de revisão/publicação registrados, sem copiar o número ilustrativo “12”. A legenda informa que são registros, não contratos únicos. |
| Indicadores circulares | Publicação, contratos com fonte e dúvidas são derivados dos dados da empresa selecionada. |
| Gráfico de etapas | Usa somente etapas aprovadas: cadastro, negociação, aguardando formalização, vigente e encerrado. Clicar filtra a carteira. |
| Calendário | Navega entre meses, marca eventos e abre o contrato. Mostra fim de vigência e aviso para não renovar como eventos distintos. |
| Saúde do cérebro | Apresenta completude do contexto: fontes vinculadas, ausência de lacuna documental e conclusões publicadas. Não é uma nota de risco jurídico. |
| “Fontes conectadas” | Renomeado para “Fontes e evidências”. Lista documentos e vínculos reais do conjunto demonstrativo; não sugere conectores externos ativos. |
| “Aprovações” | Renomeado para “Revisões e publicação”. Representa validação jurídica dos achados, não aprovação comercial ou assinatura. |
| “Portal do cliente” | Entrada funcional para conhecer o conteúdo compartilhado e explorar o personagem da empresa Horizonte. |
| Lua e sino | Lua alterna tema claro/escuro; sino abre os prazos. Não representam notificações externas. |

## 2. Sistema visual

### Paleta

- Fundo: `#EDE6DA`.
- Navegação e hero: `#111110`.
- Superfícies: branco e `#F7F3EC`.
- Acento: `#5E1A2A`; ação principal: `#8C2F45`.
- Destaque no hero: `#E8A0AC`.
- Bordas: `#E3DACB`.
- Texto secundário: `#6B665C`.
- Verde para conclusão publicada/revisada; âmbar para pendência; vermelho para falha. Todos os estados também usam texto.
- Evidência em fundo bege/dourado, com trecho destacado e localização documental.

O modo escuro usa os mesmos significados semânticos e substitui as superfícies e as cores de texto. Os componentes devem consumir tokens em vez de cores dispersas.

### Tipografia e formas

- Sora em navegação, títulos, formulários, gráficos e tabelas.
- Títulos do hero com peso 800; títulos internos com 700–800.
- Trechos documentais longos podem usar Georgia para distinguir a citação da interface.
- Navegação e hero com raio 26 px; cartões 22 px; campos 12 px; botões e badges em formato de pílula.
- Ícones lineares, com rótulos acessíveis nos controles sem texto.
- Animações curtas de entrada e interação; desabilitadas com `prefers-reduced-motion`.

## 3. Mapa de telas e ações

| Área/tela | Funcionalidade e vínculo com o PRD |
|---|---|
| Início do advogado | Pendências, publicação, carteira, calendário e histórico. RF-08. |
| Contratos | Busca, filtros por análise e etapa, inclusão e edição. RF-01. |
| Detalhe / visão geral | Empresa, fornecedor, etapa, vigência, responsável e resumo da regra. RF-01, RF-03. |
| Detalhe / documentos | Fontes e versões, inclusão de cenário de aditivo/erro e consulta de evidência. RF-02. |
| Detalhe / achados | Renovação, aviso, rescisão e responsabilidade, com evidências e proposta de correção. RF-04, RF-05. |
| Detalhe / negociação | Registros internos ou compartilhados. RF-03. |
| Revisões e publicação | Conferência, revisão e publicação de aditivo; publicação de lacuna. RF-05, RF-06. |
| Fontes e evidências | Visibilidade, vínculo, localização e estado dos documentos da empresa. RF-02, RF-04. |
| Prazos | Cálculo de aviso em dias corridos e eventos distintos de vigência/rescisão. RF-07. |
| Portal do cliente | Visão do advogado sobre o compartilhamento e entrada no perfil de empresa. RF-09. |
| Início da empresa | Dados próprios e conclusões publicadas; pendências explicitadas. RF-09. |
| Perguntar ao Klaus | Contexto do contrato, resposta, evidências e encaminhamento ao escritório. RF-10. |
| Dúvidas | Abertura, resposta e acompanhamento. RF-11. |
| Histórico | Eventos autorizados, revisões, publicações e negociação. RF-12. |
| Empresas e responsáveis | Cadastros administrativos e atribuições demonstrativas. RF-01 e matriz de acesso. |
| Usuários e configurações | Cadastros demonstrativos, situação do acesso, parâmetros e pendências AWS. |

## 4. Regras de apresentação dos dados

1. Não copiar indicadores ilustrativos do mockup como resultados do produto.
2. Não apresentar média de revisão, economia de tempo ou tendência semanal sem dados correspondentes.
3. Não chamar a contagem de contratos com fonte de “respostas corretas da IA”.
4. Uma lacuna revisada e publicada continua sendo uma lacuna, não uma conclusão substantiva.
5. Novo contrato sem documento mostra “Não analisado”; não deve parecer que tem renovação expressa ou ausência de obrigação.
6. Após um aditivo, esconder a conclusão antiga como regra atual do portal até a nova publicação.
7. O calendário não transforma fim de vigência em rescisão ou renovação confirmada.
8. Fontes internas não aparecem no portal; o aditivo só fica disponível à empresa após publicação.
9. Todo indicador é restrito à carteira selecionada. O perfil administrativo mostra volumes, sem abrir a revisão jurídica.
10. Gráficos e percentuais representam o conjunto sintético usado neste protótipo.

## 5. Jornada principal para validar o visual

1. Abrir **Início → Contratos → Alfa Cloud**.
2. Conferir a regra original de 30 dias e abrir a fonte.
3. Incluir o aditivo de exemplo.
4. Conferir a alteração nos indicadores e a pendência em **Revisões e publicação**.
5. Alternar para **Empresa** e verificar a ausência de prazo conclusivo.
6. Voltar ao advogado, revisar e publicar, compartilhando a evidência.
7. Confirmar 60 dias na tabela, no prazo calculado, no calendário e na resposta do Klaus.
8. Abrir a evidência do aditivo; verificar que os outros nove contratos não mudaram.

## 6. Responsividade e acessibilidade

- Desktop: navegação lateral fixa, conteúdo central e três blocos principais no início.
- Intermediário: calendário e carteira em duas colunas; saúde do contexto ocupa uma linha.
- Celular: menu recolhido, blocos empilhados, controles com rótulos e tabelas com rolagem interna.
- Foco visível; interação por teclado; `aria-current`, `aria-pressed` e rótulos em botões de calendário.
- Respeitar movimento reduzido.
- Textos de estado são obrigatórios; cor isolada não transmite a informação.
- O estado de tema é mantido localmente, sem alterar dados ou permissões.

## 7. Estados e limites

Telas incluem vazio, erro documental demonstrativo, pendência, publicação, lacuna e acesso não disponível. Formulários validam campos básicos e identificadores duplicados.

Este trabalho atualiza o visual e as interações de usabilidade do protótipo. Não cria autenticação real, autorização de backend, leitura de PDFs, pesquisa semântica, IA real ou infraestrutura AWS.

As funcionalidades ainda demonstrativas permanecem identificadas na interface e no README. A produção deve implementar o PRD, com fontes reais autorizadas, revisão individual, persistência no servidor e integração com IA.

## 8. Verificação

`npm run check` verifica sintaxe. `npm test` executa os fluxos de aditivo, revisão/publicação, carteira inalterada, permissões visuais, dúvidas, cadastros, fontes, indicadores, calendário, tema e responsividade.

Capturas geradas pela suíte ficam em `test-results/`: início desktop/móvel, portal, assistente, administração, fontes, revisões e modo escuro. São registros de inspeção, não certificação dos requisitos de produção.
