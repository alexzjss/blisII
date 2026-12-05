import { test, expect } from '@playwright/test';

async function route(page, path) {
  await page.evaluate(path => { location.hash = '#/' + path; }, path);
  await expect(page.locator('#main')).toBeVisible();
}
async function role(page, name) {
  await page.locator(`.role-switch [data-id="${name}"]`).click();
}

test('aditivo exige revisão e publicação, atualiza empresa e preserva outros nove contratos', async ({page}) => {
  await page.goto('/');
  await expect(page.locator('h1')).toContainText('1 contrato espera');
  await page.screenshot({path:'test-results/dashboard-desktop.png',fullPage:true});
  await page.locator('.nav-item[href="#/contracts"]').click();
  const before=await page.locator('.record-card').allTextContents();
  expect(before).toHaveLength(10);
  await page.locator('a[href="#/contract/alfa"]').first().click();
  await page.getByRole('button',{name:'Incluir aditivo de exemplo',exact:true}).click();
  await expect(page.locator('.callout.warning')).toContainText('Uma atualização aguarda revisão');
  await role(page,'client');
  await page.locator('.nav-item[href="#/agent"]').click();
  await page.getByRole('button',{name:'Qual é o prazo para não renovar?',exact:true}).click();
  await expect(page.locator('.message.assistant')).toContainText('em revisão pelo escritório');
  await expect(page.locator('.message.assistant')).not.toContainText('60 dias');
  await expect(page.locator('a[href="#/reviews"]')).toHaveCount(0);
  await role(page,'lawyer');
  await page.locator('.hero-link').click();
  await page.getByRole('button',{name:'Revisar alteração',exact:true}).click();
  await page.getByLabel('Conferi o vínculo, a vigência e o trecho que sustenta a alteração.').check();
  await page.getByRole('button',{name:'Confirmar revisão',exact:true}).click();
  await expect(page.locator('#modal')).toContainText('Achado revisado');
  await page.getByLabel('Compartilhar o aditivo e sua evidência com a empresa.').check();
  await page.getByRole('button',{name:'Publicar conclusão',exact:true}).click();
  await expect(page.locator('.big-notice')).toContainText('60');
  await page.locator('.nav-item[href="#/contracts"]').click();
  const after=await page.locator('.record-card').allTextContents();
  expect(after.slice(1)).toEqual(before.slice(1));
  expect(after[0]).toContain('60 dias');
  await role(page,'client');
  await page.locator('.nav-item[href="#/agent"]').click();
  await page.getByRole('button',{name:'Qual é o prazo para não renovar?',exact:true}).click();
  await expect(page.locator('.message.assistant')).toContainText('60 dias corridos');
  await page.locator('.citation').click();
  await expect(page.locator('#modal')).toContainText('Cláusula 2');
  await expect(page.locator('#modal')).toContainText('60 (sessenta) dias');
  await page.getByRole('button',{name:'Fechar janela'}).click();
  await page.screenshot({path:'test-results/portal-assistente.png',fullPage:true});
  await page.reload();
  await page.locator('.role-switch [data-id="client"]').click();
  await page.locator('.nav-item[href="#/contracts"]').click();
  await expect(page.locator('.record-card').first()).toContainText('60 dias');
});

test('áreas de empresa ocultam notas internas e contrato de outra empresa; dúvida chega ao advogado', async ({page}) => {
  await page.goto('/');
  await role(page,'client');
  await route(page,'contract/alfa/negotiation');
  await expect(page.locator('#main')).toContainText('Condições contratuais formalizadas');
  await expect(page.locator('#main')).not.toContainText('Nota interna da negociação');
  await route(page,'contract/aurora-1');
  await expect(page.locator('#main')).toContainText('Contrato não disponível');
  await expect(page.locator('#main')).not.toContainText('Órbita Dados');
  await page.locator('.nav-item[href="#/sources"]').click();
  await expect(page.locator('.record-card').filter({hasText:'Gama Logística'})).toContainText('Em revisão');
  await expect(page.locator('.record-card').filter({hasText:'Gama Logística'})).not.toContainText('Lacuna documental');
  await page.locator('.nav-item[href="#/questions"]').click();
  await page.getByRole('button',{name:'Registrar dúvida',exact:true}).click();
  await page.getByLabel('Sua pergunta').fill('Podemos renegociar a antecedência para 45 dias?');
  await page.locator('#modal').getByRole('button',{name:'Registrar dúvida',exact:true}).click();
  await expect(page.locator('#main')).toContainText('Podemos renegociar');
  await role(page,'lawyer');
  await page.locator('.nav-item[href="#/questions"]').click();
  await page.locator('.question-card').filter({hasText:'Podemos renegociar'}).getByRole('button',{name:'Responder'}).click();
  await page.getByLabel('Resposta do escritório').fill('Vamos avaliar a proposta e formalizar a alteração antes de mudar a regra vigente.');
  await page.getByRole('button',{name:'Publicar resposta'}).click();
  await role(page,'client');
  await page.locator('.nav-item[href="#/questions"]').click();
  await expect(page.locator('.question-card').filter({hasText:'Podemos renegociar'})).toContainText('Vamos avaliar a proposta');
});

test('administração cadastra empresa e usuário; novo contrato não inventa regra de renovação', async ({page}) => {
  await page.goto('/');
  await role(page,'admin');
  await page.getByRole('button',{name:'Nova empresa',exact:true}).click();
  await page.getByLabel('Razão social / nome').fill('Empresa Teste');
  await page.getByLabel('Setor',{exact:true}).fill('Serviços');
  await page.getByRole('button',{name:'Cadastrar empresa'}).click();
  await expect(page.locator('#main')).toContainText('Empresa Teste');
  await page.locator('.nav-item[href="#/users"]').click();
  await page.getByRole('button',{name:'Novo usuário'}).click();
  await page.getByLabel('Nome',{exact:true}).fill('Pessoa de Teste');
  await page.getByLabel('E-mail demonstrativo').fill('pessoa@example.test');
  await page.getByRole('button',{name:'Cadastrar usuário'}).click();
  await expect(page.locator('.record-grid')).toContainText('pessoa@example.test');
  await page.screenshot({path:'test-results/administracao.png',fullPage:true});
  await role(page,'lawyer');
  await page.getByRole('button',{name:'Novo contrato'}).click();
  await page.getByLabel('Fornecedor',{exact:true}).fill('Fornecedor Novo');
  await page.getByLabel('Título do contrato').fill('Prestação de serviços');
  await page.getByRole('button',{name:'Salvar contrato'}).click();
  await page.locator('.nav-item[href="#/contracts"]').click();
  await page.getByRole('link',{name:'Abrir contrato Fornecedor Novo',exact:true}).click();
  await expect(page.locator('#main')).toContainText('Aguardando documentos');
  await expect(page.locator('#main')).not.toContainText('60 dias');
  await expect(page.locator('#main')).not.toContainText('Renovação expressa');
  await page.locator('.nav-item[href="#/agent"]').click();
  await page.locator('#chat-contract').selectOption({label:'Fornecedor Novo'});
  await page.getByRole('button',{name:'Qual é o prazo para não renovar?',exact:true}).click();
  await expect(page.locator('.message.assistant')).toContainText('Ainda não há documentos analisados');
});

test('navegação, erros demonstrativos e layout responsivo', async ({page}) => {
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto('/');
  for(const screen of ['clients','contracts','reviews','sources','portal','deadlines','agent','questions','history']) {
    await page.locator(`.nav-item[href="#/${screen}"]`).click();
    await expect(page.locator('h1')).toBeVisible();
  }
  await route(page,'contract/alfa/documents');
  await page.getByRole('button',{name:'Adicionar documento',exact:true}).first().click();
  await page.getByLabel('Cenário').selectOption('unreadable');
  await page.getByRole('button',{name:'Simular inclusão'}).click();
  await expect(page.locator('.callout.danger')).toContainText('não contém texto selecionável');
  await page.getByRole('button',{name:'Tentar novamente'}).click();
  await expect(page.locator('.callout.danger')).toHaveCount(0);
  await page.setViewportSize({width:390,height:844});
  for(const screen of ['dashboard','contracts','reviews','sources','portal','agent','questions']) {
    await route(page,screen);
    await page.waitForTimeout(100);
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);
    expect(overflow,`${screen} apresenta overflow horizontal`).toBe(false);
  }
  await route(page,'dashboard');
  await page.locator('#toast').evaluate(el=>el.classList.remove('visible'));
  await page.waitForTimeout(250);
  await page.screenshot({path:'test-results/dashboard-mobile.png',fullPage:true});
  expect(errors).toEqual([]);
});

test('painel Klaus usa dados da carteira e calendário, gráficos e indicadores navegam', async ({page}) => {
  await page.goto('/');
  await expect(page.locator('.metric-card').first()).toContainText('90%');
  await expect(page.locator('.metric-card').first()).toContainText('9 de 10 contratos');
  await page.locator('[data-action="calendar-day"][data-id="2026-12-16"]').click();
  await expect(page.locator('.calendar-selection')).toContainText('Elo Telecom');
  await page.locator('.calendar-selection a').click();
  await expect(page.locator('h1')).toHaveText('Elo Telecom');
  await page.locator('.nav-item[href="#/dashboard"]').click();
  await page.locator('[data-action="calendar-month"][data-id="1"]').click();
  await expect(page.locator('.calendar-heading')).toContainText('janeiro');
  await page.locator('[data-action="stage"][data-id="Vigente"]').click();
  await expect(page.locator('.active-filter')).toContainText('Vigente');
  await expect(page.locator('.record-card')).toHaveCount(10);
  await page.getByRole('button',{name:'Remover filtro de etapa'}).click();
  await expect(page.locator('.active-filter')).toHaveCount(0);
  await page.locator('.nav-item[href="#/dashboard"]').click();
  await page.locator('.metric-card[data-id="published"]').click();
  await expect(page.locator('.record-card')).toHaveCount(9);
  await page.locator('.nav-item[href="#/dashboard"]').click();
  await page.locator('.metric-card[data-id="sources"]').click();
  await expect(page.locator('h1')).toHaveText('Fontes que sustentam cada resposta.');
  await expect(page.locator('.record-card')).toHaveCount(10);
  await page.locator('.record-card').first().getByRole('button',{name:'Abrir fonte'}).click();
  await expect(page.locator('#modal')).toContainText('Cláusula 8');
  await page.getByRole('button',{name:'Fechar janela'}).click();
  await page.screenshot({path:'test-results/klaus-fontes.png',fullPage:true});
});

test('identidade Klaus em desktop, portal, modo escuro e telas de revisão', async ({page}) => {
  await page.goto('/');
  await expect(page.locator('.brand')).toHaveText('Klaus');
  await expect(page.locator('body')).toHaveCSS('background-color','rgb(237, 230, 218)');
  const font=await page.evaluate(async()=>{await document.fonts.ready;return document.fonts.check('600 14px Sora');});
  expect(font).toBe(true);
  await page.locator('.nav-item[href="#/reviews"]').click();
  await page.screenshot({path:'test-results/klaus-revisoes.png',fullPage:true});
  await page.locator('.nav-item[href="#/portal"]').click();
  await page.getByRole('button',{name:'Explorar portal da empresa'}).click();
  await expect(page.locator('.role-switch [data-id="client"]')).toHaveAttribute('aria-pressed','true');
  await page.screenshot({path:'test-results/klaus-portal.png',fullPage:true});
  await page.getByRole('button',{name:'Ativar modo noturno'}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await page.screenshot({path:'test-results/klaus-dark.png',fullPage:true});
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await page.getByRole('button',{name:'Ativar modo claro'}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
});
