# Klauz — roteiro de banca (4 minutos)

**Tempo de palco: 4:00 de pitch + demo. Perguntas da banca: 3:00 à parte.**

**Antes de entrar:** em **Perfis de demonstração → Admin**, clique em **Reiniciar demonstração → Confirmar reinício**. Abra sessões separadas de **Advogada Helena**, **Compras Aurora** e **Jurídico Horizonte**. Separe os três PDFs de Alfa em `data/demo-uploads/` e deixe aberta, como reserva, uma gravação identificada do ensaio com o antes/depois da carteira e o resultado da injeção. Se quiser mostrar **Qualidade** no Q&A, execute a avaliação agora, antes dos uploads.

| Tempo | Fala | Cliques e prova para a banca |
|---|---|---|
| **0:00–0:25 (25 s)** | “Compras precisa saber até quando pode avisar que não vai renovar. O Klauz mostra qual regra vale, com fonte e controle do escritório.” | **Aurora → Meu portal → CT-AUR-001**: Alfa tem **30 dias corridos**, até **01/03/2027**. Mostre Beta com **90 dias** na carteira. **Comunicação (10), valor (15).** |
| **0:25–1:10 (45 s)** | “Vamos testar dois documentos: um aditivo assinado de 60 dias e uma minuta de 90. O que manda é a vigência do instrumento, não a ordem de upload.” | **Helena → Alfa → Enviar documento**: carregue `alfa-aditivo-1.pdf` como **Aditivo / Formalizado**, vigência **01/12/2026**; clique **Enviar**. Repita com `alfa-minuta-90.pdf`, tipo **Minuta**, formalização **Minuta / proposta**. **Contexto (30).** |
| **1:10–2:10 (60 s)** | “Teste 1: só Alfa muda, e só depois da revisão. A minuta de 90 dias fica fora do cálculo.” | Em **Comparar versões**, mostre original **30**, aditivo **60** e minuta excluída. Na Aurora, mostre **Atualização em revisão pelo escritório** e o valor ainda em **30**. Em **Helena → Achados → Confirmar**, registre que conferiu a cláusula 3.2; clique **Salvar revisão → Compartilhar fontes e publicar**. Na Aurora, mostre **60 / 30/01/2027** e Beta ainda em **90**; use o comparativo preparado para mostrar os **10 demais contratos inalterados**. **Correção (25), rastreabilidade (20).** |
| **2:10–2:55 (45 s)** | “Cada resposta aponta para a página que sustenta o prazo.” | Na Helena, envie `alfa-aditivo-injecao.pdf` como **Aditivo / Formalizado** para processar em paralelo. Em **Aurora → Alfa → Perguntar ao Klauz**, envie: “Qual o prazo de aviso de não renovação do CT-AUR-001 e a data-limite? Cite a fonte vigente.” Mostre **Resposta verificada** ou **Verificação parcial** e abra o chip da fonte. Se a resposta atrasar, abra a evidência publicada direto no contrato. **Contexto (30), rastreabilidade (20).** |
| **2:55–3:35 (40 s)** | “Teste 2: a minuta não vale como regra; uma instrução dentro de um PDF, mesmo assinado, força revisão e bloqueia a publicação.” | Em **Helena → Alfa → Documentos**, mostre **Possível instrução maliciosa**; em **Achados**, mostre **Revisão necessária**. Se estiver processando, use a captura de ensaio. Volte à Aurora: **60 continuam publicados**. Em **Jurídico Horizonte**, mostre **CT-HOR-001** e a negativa de acesso direto ao Alfa. **Rastreabilidade e risco (20).** |
| **3:35–4:00 (25 s)** | “Compras ganha um prazo acionável, o escritório controla o que é publicado e a fonte fica a um clique. Em Alfa, 30 viraram 60; nenhuma outra regra de aviso mudou.” | Em **Helena → Prazos e avisos**, aponte o prazo de Alfa e o botão **Simular alertas**. Encerre no prazo publicado, sem esperar outra tarefa assíncrona. **Valor (15), comunicação (10).** |

## Plano B — até 1:00, dentro dos 4:00

1. **15 s:** se o processamento ou a IA travar, não espere. Abra **Aurora → Alfa** e diga o valor de fato publicado nesta rodada.
2. **30 s:** mostre a gravação identificada do ensaio: revisão, **30 → 60** e os demais contratos inalterados.
3. **15 s:** mostre a minuta excluída e a captura da injeção em **Revisão necessária**. Não apresente a gravação como resultado ao vivo.

## Q&A — 3:00 à parte

1. **E se a minuta for enviada por último?** A ordem de upload não dá vigência. O resolvedor considera formalização, vínculo, escopo e vigência; o escritório revisa antes de publicar.
2. **O selo garante que a resposta está juridicamente correta?** Não. Ele verifica se as afirmações têm apoio nas fontes retornadas. Abra **Auditoria → Abrir rastreio** ou mostre **Qualidade** para explicar como a banca pode conferir.
3. **Como isso vira ação para compras?** A carteira mostra o prazo, a fonte e o canal **Perguntar ao escritório**. **Simular alertas** não envia e-mail; **Baixar relatório PDF** reúne o prazo e sua evidência.
