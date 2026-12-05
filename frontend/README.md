# Klauz · frontend

Com o backend local em `localhost:8000`, execute `npm ci` e `npm run dev`.
As extensões usam a API real por padrão.

Para testar a apresentação antes de todos os endpoints estarem disponíveis, inicie o Vite com `VITE_KLAUZ_MOCKS=true npm run dev` (ou use a mesma variável no build).
Para simular apenas algumas extensões, informe uma lista separada por vírgulas. Exemplo: `VITE_KLAUZ_MOCKS=avaliacao,auditoria npm run dev`.
Opções: `chat`, `prazos`, `comparacao`, `pdf`, `avaliacao`, `auditoria`, `duvidas`, `regras` e `seguranca`.

O modo simulado é identificado na interface. Login e carteira continuam usando a API real; escritas simuladas não são persistidas. A comparação, o PDF e os exemplos de regras e segurança usam o contrato de demonstração CT-AUR-001.
Início, filtros de etapa e Negociação usam exclusivamente dados reais da carteira autorizada.
