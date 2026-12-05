# Klauz

Hub jurídico B2B2C para revisão de contratos com evidências e publicação de regras para empresas clientes.

Consulte a [especificação técnica](docs/design-spec.md) e o [plano do produto](docs/klauz-revisao-e-plano.md).

## Protótipo navegável Klaus

A referência visual atual usa a identidade **Klaus**, conforme o mockup fornecido pelo grupo: fundo bege, navegação preta, ações em vinho e tipografia Sora. Para aparência e componentes, siga o [direcionamento visual Klaus](prototipo-clm/DIRECIONAMENTO-VISUAL-KLAUS.md), que atualiza a paleta preliminar da especificação técnica. A definição comercial de nome e domínio permanece com o grupo.

**Para abrir sem instalação:** baixe [Klaus-Plataforma-Final.html](Klaus-Plataforma-Final.html) pelo botão de download do GitHub e abra o arquivo no navegador. Ele contém código, estilos, imagens e fonte; não precisa de servidor.

O protótipo apresenta:

- Áreas de advogado, empresa cliente e administração.
- Contratos, documentos demonstrativos, negociação, evidências, revisão e publicação.
- Calendário, indicadores, filtros, dúvidas e assistente contextual simulado.
- Fluxo de aditivo que altera Alfa de 30 para 60 dias após revisão e publicação, preservando os outros nove contratos.
- Visual responsivo, modos claro/escuro e persistência no navegador.

Os dados são sintéticos. IA, autenticação, autorização e processamento de PDF são demonstrativos; este artefato não constitui a implementação de produção nem comprova a integração real exigida pelo evento.

## Documentação do produto

| Documento | Finalidade |
|---|---|
| [PRD v1.0](docs/PRD-CLM-Cerebro-Juridico-v1.0.md) | Escopo completo, regras, permissões e critérios de aceite. |
| [Cruzamento com o guia BLIS II](docs/Cruzamento-PRD-Guia-BLIS-II.md) | Aderência ao desafio, evidências e entregas para a banca. |
| [Direcionamento visual](prototipo-clm/DIRECIONAMENTO-VISUAL-KLAUS.md) | Relação entre mockup, telas e requisitos. |
| [Tokens visuais](prototipo-clm/design-tokens.json) | Cores, fontes, espaçamentos e componentes. |
| [Guia do protótipo](prototipo-clm/README.md) | Jornadas, limites e instruções técnicas. |
| [Especificação técnica](docs/design-spec.md) | Arquitetura e fatia vertical para implementação. |
| [Plano inicial](docs/klauz-revisao-e-plano.md) | Priorização do MVP para o evento. |

O PRD descreve o escopo do produto; o plano técnico propõe uma fatia para o evento. O protótipo é a referência de usabilidade, sem substituir os requisitos de segurança e backend.

## Desenvolver e verificar

Requisito: Node.js 20+.

```sh
cd prototipo-clm
npm ci
npm start
```

Abra `http://127.0.0.1:4173`.

```sh
npm run check
npm test
npm run build:standalone
```

Os testes usam Microsoft Edge instalado; `PLAYWRIGHT_CHANNEL=chrome` seleciona Chrome. A variável `PORT` permite usar outra porta local, inclusive nos testes. O comando de build atualiza o HTML independente na raiz do repositório.

A fonte Sora é distribuída sob a [SIL Open Font License](prototipo-clm/SORA-OFL.txt), incluída também no HTML independente.
