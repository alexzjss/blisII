# Klaus — protótipo navegável do CLM com cérebro jurídico

Protótipo de interface baseado no PRD v1.0, no cruzamento com o guia BLIS II e na referência visual `klaus-painel.html` fornecida pelo usuário.

**Visual Klaus:** fundo bege, navegação preta, ações em vinho, cartões arredondados, símbolo do mockup e tipografia Sora servida localmente. A definição comercial do nome e do domínio continua com o grupo.

O direcionamento para o desenvolvedor está em [DIRECIONAMENTO-VISUAL-KLAUS.md](DIRECIONAMENTO-VISUAL-KLAUS.md), acompanhado por [design-tokens.json](design-tokens.json).

## Abrir

Requisito: Node.js 20 ou superior.

Na pasta `prototipo-clm`, execute:

```sh
npm ci
npm start
```

Abra **http://127.0.0.1:4173**.

O servidor usa módulos nativos do Node.js. `npm ci` instala a fonte Sora local e as ferramentas de teste; a interface não depende de Google Fonts em tempo de execução. Não abra o HTML diretamente via `file://`, pois a aplicação utiliza módulos JavaScript.

O servidor escuta somente na máquina local. Não configura nem publica infraestrutura AWS.

### Arquivo único para compartilhar

Execute `npm run build:standalone` para gerar `../Klaus-Plataforma-Final.html`. O arquivo inclui JavaScript, CSS, símbolo, favicon, fonte Sora e sua licença; pode ser aberto diretamente no navegador sem instalação. O aviso sobre `file://` acima se refere somente ao `index.html` de desenvolvimento.

A fonte Sora é distribuída sob a [SIL Open Font License 1.1](SORA-OFL.txt).

## O que está disponível

| Área | Telas e interações |
|---|---|
| Advogado | Dashboard por empresa, indicadores navegáveis, calendário, clientes, carteira com busca e filtros por etapa, cadastro e edição, documentos, fontes e evidências, negociação, revisão, prazos, histórico, dúvidas, acesso à experiência do cliente e Klaus. |
| Empresa | Dashboard, calendário, carteira, documentos e fontes compartilhados, conclusões publicadas, negociação compartilhada, prazos, histórico autorizado, Klaus e dúvidas para o escritório. |
| Administração | Panorama administrativo, cadastro de empresas, atribuição de responsável, usuários demonstrativos, ativação/desativação de cadastro e preferências. |

Os perfis são escolhidos no seletor superior. No celular, o botão de menu abre a navegação lateral.

O botão de lua no rodapé da navegação alterna o tema claro/escuro. A preferência é mantida no navegador. Todas as telas, formulários e visualizadores usam os mesmos tokens.

Os indicadores são calculados sobre o conjunto de dados atual. Percentuais, totais e eventos não repetem os números ilustrativos do mockup. Revisar/publicar um aditivo atualiza os indicadores e o calendário. Nenhuma métrica de “tempo economizado” ou integração externa ativa foi inventada.

O perfil da empresa é fixado na Horizonte Tecnologia. O perfil do advogado pode alternar entre empresas para explorar carteiras distintas. O perfil administrativo não apresenta a revisão jurídica.

## Fluxo principal — aditivo de 30 para 60 dias

1. Entre como **Advogado**.
2. Abra **Alfa Cloud**, pelo dashboard ou pela carteira.
3. Confira a regra inicial de **30 dias** e abra sua evidência.
4. Clique em **Incluir aditivo de exemplo**.
5. Alterne para **Empresa**. O contrato estará em revisão e o assistente não apresentará os 30 dias como conclusão atual.
6. Volte ao **Advogado**, abra Alfa e clique em **Revisar alteração**.
7. Confirme a conferência do vínculo, vigência e trecho.
8. Autorize o compartilhamento da evidência e clique em **Publicar conclusão**.
9. Volte à **Empresa**, consulte Alfa e pergunte ao assistente sobre o aviso.
10. O resultado passa a **60 dias**; os outros nove contratos da Horizonte permanecem iguais.

A data de referência da demonstração é **05/12/2026**. O contrato Alfa termina em 28/02/2027. Seus avisos são calculados em dias corridos: 30 dias corresponde a 29/01/2027; 60 dias, a 30/12/2026.

Os avisos para impedir renovação são apresentados separadamente das condições de rescisão.

## Outros percursos para validar

- **Lacuna documental:** Gama Logística remete a um aditivo ausente. O advogado pode revisar e publicar a lacuna; o sistema não inventa um prazo.
- **Negociação:** inclua uma nota interna e outra compartilhada. No perfil Empresa, somente a compartilhada aparece.
- **Dúvida:** registre uma pergunta como Empresa, responda como Advogado e volte ao portal para ler a resposta.
- **Evidência:** abra uma fonte na tabela de achados ou na resposta do assistente.
- **Falha de documento:** em Adicionar documento, simule PDF sem texto ou falha de processamento; confira a mensagem e a nova tentativa.
- **Cadastro:** adicione um contrato; ele deve aguardar documentos e não apresentar uma regra automática inventada.
- **Administração:** crie uma empresa, atribua um responsável e cadastre um usuário fictício.
- **Isolamento visual:** como Empresa, a navegação não apresenta outra empresa nem notas internas.
- **Responsabilidade:** consulte as categorias de rescisão e limitação de responsabilidade nos achados e no assistente.

## Persistência e restauração

Alterações de dados são persistidas em `localStorage`, somente neste navegador e nesta origem.

O botão **Restaurar demonstração**, no rodapé, limpa os dados do protótipo após confirmação e restaura os exemplos iniciais. Não modifica serviços externos.

Se o navegador bloquear armazenamento local, a aplicação informa que as alterações duram apenas durante a sessão.

O perfil selecionado não é uma sessão autenticada. Ao recarregar a página, a interface volta ao perfil padrão do advogado; os registros demonstrativos continuam salvos.

## Limites explícitos

Este é um protótipo de usabilidade, não a implementação de produção do PRD.

- Todos os nomes, contratos, usuários, documentos e registros são fictícios.
- Documentos são transcrições sintéticas em uma interface de leitura; não existe extração de texto de PDFs.
- Inclusão de documentos utiliza cenários pré-definidos. Arquivos reais não são enviados.
- O assistente usa respostas roteirizadas por assunto e situação do contrato. Não há chamada a LLM, Bedrock ou API externa.
- A busca do assistente está restrita ao contrato selecionado; não há pesquisa semântica na carteira inteira.
- Revisão/publicação funciona no fluxo do aditivo e da lacuna. Correções livres são registradas como propostas no histórico interno, sem alterar automaticamente o achado estruturado.
- A autenticação, as permissões e a separação de empresas são representações de interface. Os dados sintéticos estão no frontend; isso **não é uma barreira de segurança**.
- Cadastros de usuários e atribuições são demonstrativos. Não criam credenciais, não enviam convites e não transformam os personagens fixos do seletor em usuários reais.
- Preferências de avisos podem ser salvas, mas não há agendador, mensagens externas ou notificações reais.
- No fluxo de alteração do aditivo, conversas demonstrativas daquele contrato são reiniciadas para não mostrar uma resposta antiga como atual. A política de histórico versionado deve ser implementada no produto real.
- Não há AWS, banco de dados de produção, assinatura, upload real, backups externos ou deploy neste projeto.
- Nome, layout e detalhes visuais são propostas para revisão do grupo.

O protótipo não comprova o requisito do BLIS II de uma IA real consumindo a camada de contexto durante a execução. Essa integração faz parte do desenvolvimento seguinte.

## Relação com o PRD

| Requisito | Representação no protótipo |
|---|---|
| RF-01 | Cadastros, carteira, filtros e contexto por empresa. |
| RF-02 | Lista e leitura de fontes sintéticas, inclusão de aditivo pré-definido e estados de erro. |
| RF-03 | Etapa contratual editável, negociação interna/compartilhada e histórico. |
| RF-04 | Achados pré-definidos de renovação, aviso, rescisão e responsabilidade. |
| RF-05 | Revisar/publicar aditivo; revisar/publicar lacuna; registrar proposta de correção. |
| RF-06 | Aditivo invalida a conclusão, exige revisão e atualiza apenas Alfa. |
| RF-07 | Cálculo de dias corridos e avisos visuais com data-base fixa. |
| RF-08 | Dashboard e navegação do advogado. |
| RF-09 | Portal da empresa com filtros visuais de compartilhamento. |
| RF-10 | Assistente roteirizado, fontes e tratamento de pendências. |
| RF-11 | Registro, resposta e acompanhamento de dúvidas. |
| RF-12 | Eventos, registros internos/compartilhados e arquivamento de contratos. |

## Estrutura técnica

- `index.html`: estrutura da aplicação.
- `styles.css`: identidade visual e layouts responsivos.
- `klaus-symbol.svg`: símbolo adaptado da referência fornecida.
- `design-tokens.json`: cores, tipografia, espaçamento e componentes para implementação.
- `DIRECIONAMENTO-VISUAL-KLAUS.md`: relações entre o mockup, as telas e as regras do PRD.
- `data.js`: conjunto sintético inicial e transcrições.
- `app.js`: navegação, telas, interações e persistência local.
- `server.mjs`: servidor estático local, com lista explícita de arquivos permitidos.
- `tests/prototype.spec.mjs`: testes de fluxos com Playwright.

Não foi introduzido Redux. Caso a implementação de produção use Redux, aplicam-se as convenções de Redux Toolkit previstas no PRD.

## Verificações

Para verificar sintaxe:

```sh
npm run check
```

Para instalar dependências de teste e executar os testes:

```sh
npm ci
npm test
```

Os testes usam Microsoft Edge instalado na máquina. É possível definir `PLAYWRIGHT_CHANNEL=chrome` para usar o Google Chrome instalado.

A suíte cobre:

1. Aditivo, revisão, publicação, resposta no portal, persistência e preservação dos outros nove contratos.
2. Visibilidade de notas, bloqueio visual de outro cliente e ciclo de pergunta/resposta.
3. Cadastro administrativo e contrato sem análise, sem fabricar condições jurídicas.
4. Navegação, cenário de erro e ausência de rolagem horizontal da página em viewport móvel.
5. Indicadores derivados da carteira, filtros por etapa, calendário e abertura de fontes.
6. Identidade Klaus, fonte local, experiência do portal e persistência do tema escuro.

Capturas e rastros de teste ficam em `test-results/`, ignorado pelo Git.

Esses testes validam o protótipo. Não certificam autenticação, isolamento de backend, análise jurídica ou conformidade integral com os critérios de produção.

## Próxima etapa de desenvolvimento

Validar navegação e linguagem com o grupo. Depois, usar o PRD como referência para implementar autenticação, autorização no backend, armazenamento privado, processamento documental, camada de contexto e IA real.

**Alex:** confirmar saldo/validade dos créditos AWS, cobertura de consumo dos modelos, acesso ao Bedrock e limite de gasto antes de habilitar uso pago.
