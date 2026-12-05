# Klauz · frontend

Com o backend local em `localhost:8000`, execute `npm ci` e `npm run dev`.
As extensões usam a API real por padrão.

Para testar a apresentação antes de todos os endpoints estarem disponíveis, inicie o Vite com `VITE_KLAUZ_MOCKS=true npm run dev` (ou use a mesma variável no build).
Para simular apenas algumas extensões, informe uma lista separada por vírgulas. Exemplo: `VITE_KLAUZ_MOCKS=avaliacao,auditoria npm run dev`.
Opções: `chat`, `prazos`, `comparacao`, `pdf`, `avaliacao`, `auditoria`, `duvidas`, `regras` e `seguranca`.

O modo simulado é identificado na interface. Login e carteira continuam usando a API real; escritas simuladas não são persistidas. A comparação, o PDF e os exemplos de regras e segurança usam o contrato de demonstração CT-AUR-001.
Início, filtros de etapa e Negociação usam exclusivamente dados reais da carteira autorizada.

### Regressão manual: sair e trocar de perfil

1. Entre com **Advogada Helena**, mude o tema e abra o assistente. Envie uma pergunta ou deixe texto no campo.
2. Clique **Sair** sem recarregar a página. A tela de login deve aparecer de imediato, sem navegação interna ou assistente. Confirme na aba Rede que `POST /api/auth/logout` expirou o cookie de sessão.
3. Na mesma aba, entre com **Jurídico Horizonte**. Confirme que aparece o portal da Horizonte, sem dados da Aurora. Abra o assistente e a busca: ambos devem estar vazios e o tema escolhido deve continuar ativo.

### Administração, datas manuais e alertas

Em uma stack **local descartável**, com a carteira inicial carregada e o frontend e a API no mesmo endereço, execute:

```sh
KLAUZ_ADMIN_TEST_URL=http://localhost:8013 node --test tests/admin-dates-alerts.test.mjs
```

O teste usa Chrome via Playwright e cria registros de administração, configura alertas e altera datas do contrato de demonstração. Não execute em uma carteira que precise ser preservada. Opcionalmente, defina `KLAUZ_SCREENSHOTS` para salvar capturas; nenhuma captura exibe senhas temporárias.

### Demo guiada

Clique **Iniciar demonstração** na tela de login, na barra superior ou em `/demo-guiada`. Após a confirmação, o tour percorre as telas reais, troca a sessão entre os perfis de demonstração e termina como cliente Aurora. O reset exclui todos os contratos e documentos que não fazem parte da carteira inicial da demonstração; use apenas uma stack descartável.

O **Modo técnico** em `/demo-guiada` mostra as verificações detalhadas e usa tokens Bearer sem alterar o login atual.

Para verificar o fluxo automático contra uma stack local descartável:

```sh
KLAUZ_TOUR_TEST_URL=http://localhost:5180 node --test tests/visual-tour.test.mjs
```
