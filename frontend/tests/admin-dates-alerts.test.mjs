import assert from "node:assert/strict";
import { join } from "node:path";
import { test } from "node:test";
import { expect, chromium } from "@playwright/test";

const origin = process.env.KLAUZ_ADMIN_TEST_URL;
const screenshots = process.env.KLAUZ_SCREENSHOTS;
const justification = "Data conferida no documento assinado.";

test("administração, datas manuais e alertas contra a carteira local", { skip: !origin, timeout: 120_000 }, async () => {
  assert.match(new URL(origin).hostname, /^(localhost|127\.0\.0\.1)$/);
  const browser = await chromium.launch({ executablePath: process.env.KLAUZ_CHROME_EXECUTABLE });
  try {
    const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, permissions: ["clipboard-read", "clipboard-write"] });
    const page = await context.newPage();
    const dialog = page.getByRole("dialog");
    const suffix = String(Date.now());
    const company = `Empresa Teste ${suffix}`;
    const editedCompany = `Empresa Revisada ${suffix}`;
    const lawyer = `Advogado Teste ${suffix}`;
    const editedLawyer = `Advogado Revisado ${suffix}`;
    const shot = async (name, mask = []) => {
      if (screenshots) await page.screenshot({ path: join(screenshots, `${name}.png`), mask });
    };
    async function login(role, path) {
      await context.clearCookies();
      await page.goto(origin + "/login");
      await page.locator("button.demo-login").filter({ hasText: role }).click();
      await page.waitForURL(origin + path);
    }
    async function passwordOnce() {
      await expect(dialog).toHaveAccessibleName("Senha temporária");
      assert.ok((await dialog.getByRole("textbox").inputValue()).length >= 8);
      await dialog.getByRole("button", { name: "Copiar senha" }).click();
      await expect(dialog.getByRole("status")).toHaveText("Senha copiada.");
      await shot("senha-temporaria-oculta", [dialog.getByRole("textbox")]);
      await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
      await expect(dialog).toHaveCount(0);
      await page.evaluate(() => navigator.clipboard.writeText(""));
    }

    await login("Admin", "/inicio");
    await page.getByRole("link", { name: "Administração", exact: true }).click();
    await page.getByRole("button", { name: "Nova empresa" }).click();
    await dialog.getByLabel("Nome", { exact: true }).fill(company);
    await dialog.getByLabel("CNPJ").fill(suffix.padStart(14, "0"));
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    await page.getByRole("button", { name: `Editar empresa ${company}` }).click();
    await dialog.getByLabel("Nome", { exact: true }).fill(editedCompany);
    await dialog.getByLabel("Empresa ativa").uncheck();
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    const companyRow = page.getByRole("listitem").filter({ hasText: editedCompany });
    await expect(companyRow).toContainText("Inativa");
    await companyRow.getByRole("button", { name: `Editar empresa ${editedCompany}` }).click();
    await dialog.getByLabel("Empresa ativa").check();
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    await expect(companyRow).toContainText("Ativa");
    await shot("empresas");

    await page.getByRole("button", { name: "Novo usuário" }).click();
    await dialog.getByLabel("Nome", { exact: true }).fill(lawyer);
    await dialog.getByLabel("E-mail").fill(`teste.${suffix}@klauz.demo`);
    await dialog.getByLabel("Perfil").selectOption("advogado");
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    await passwordOnce();
    await page.getByRole("button", { name: `Editar usuário ${lawyer}` }).click();
    await dialog.getByLabel("Nome", { exact: true }).fill(editedLawyer);
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    await page.getByRole("button", { name: `Redefinir senha de ${editedLawyer}` }).click();
    await dialog.getByRole("button", { name: "Gerar senha temporária" }).click();
    await passwordOnce();
    await page.getByRole("button", { name: `Editar usuário ${editedLawyer}` }).scrollIntoViewIfNeeded();
    await shot("usuarios-sem-senha");
    await page.getByRole("button", { name: `Editar atribuições de ${editedLawyer}` }).click();
    await dialog.getByLabel(editedCompany, { exact: true }).check();
    await shot("atribuicoes");
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    const assignment = page.getByRole("listitem").filter({ has: page.getByRole("button", { name: `Editar atribuições de ${editedLawyer}` }) });
    await expect(assignment).toContainText(editedCompany);
    await assignment.getByRole("button").click();
    await dialog.getByLabel(editedCompany, { exact: true }).uncheck();
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    await expect(assignment).toContainText("Nenhuma empresa atribuída");
    await page.getByRole("button", { name: `Editar usuário ${editedLawyer}` }).click();
    await dialog.getByLabel("Usuário ativo").uncheck();
    await dialog.getByRole("button", { name: "Salvar", exact: true }).click();
    const account = page.getByRole("listitem").filter({ has: page.getByRole("button", { name: `Editar usuário ${editedLawyer}` }) });
    await expect(account).toContainText("Inativo");
    await account.scrollIntoViewIfNeeded();
    await shot("usuario-inativo");
    console.log("LIVE: empresa criada, editada, desativada e reativada; usuário criado, editado e desativado; senha copiada uma vez na criação e redefinição; atribuição salva e removida.");

    await login("Advogada", "/inicio");
    const deadlines = await (await page.request.get(origin + "/api/prazos?horizonte=365")).json();
    const target = deadlines.itens.find((row) => row.code.startsWith("CT-AUR-") && row.code !== "CT-AUR-001");
    assert.ok(target, "Expected a second Aurora contract with a published notice deadline");
    const activeConfig = { empresa_id: target.empresa_id, antecedencias: [30, 7, 0], ativo: true, categorias: ["aviso_nao_renovacao", "termino_vigencia"], canais: ["app", "email_simulado"] };
    assert.ok((await page.request.put(origin + "/api/alertas/config", { data: activeConfig })).ok());
    const contract = `${origin}/contratos/${target.contract_id}`;
    await page.goto(contract);
    await page.getByRole("button", { name: "Datas manuais", exact: true }).click();
    await dialog.getByLabel("Campo").selectOption("data_limite_aviso");
    await dialog.getByLabel("Data", { exact: true }).fill(deadlines.hoje);
    const justificationInput = dialog.getByRole("textbox", { name: /^Justificativa/ });
    await justificationInput.fill("    curta  ");
    await dialog.getByRole("button", { name: "Salvar data manual" }).click();
    await expect(dialog.getByRole("alert")).toContainText("pelo menos 10 caracteres");
    await justificationInput.fill(justification);
    await dialog.getByRole("button", { name: "Salvar data manual" }).click();
    await expect(dialog.getByText("Data manual salva.")).toBeVisible();
    await expect(dialog.getByTitle(justification)).toBeVisible();
    await shot("datas-manuais");
    await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
    await expect(page.locator(".rule-detail").getByTitle(justification)).toBeVisible();
    await expect(page.locator(".detail-actions").getByRole("button", { name: "Editar", exact: true })).toHaveCount(1);
    await shot("contrato-data-manual");
    await page.goto(origin + "/prazos");
    await expect(page.locator(".deadline-item").getByTitle(justification)).toBeVisible();
    await shot("prazos");

    await page.getByRole("button", { name: /^Abrir alertas/ }).click();
    await expect(dialog.getByTitle(justification)).toBeVisible();
    await shot("alertas");
    await dialog.getByRole("button", { name: "Configurar alertas" }).click();
    await dialog.getByLabel("Escopo").selectOption({ label: "Aurora Varejo S.A." });
    await dialog.getByLabel("Antecedências em dias").fill("10, 10");
    await dialog.getByRole("button", { name: "Salvar configuração" }).click();
    await expect(dialog.getByRole("alert")).toContainText("antecedências distintas");
    await dialog.getByLabel("Antecedências em dias").fill("14, 7, 0");
    await dialog.getByLabel("Ativar alertas").uncheck();
    await dialog.getByRole("button", { name: "Salvar configuração" }).click();
    await expect(dialog.getByRole("status")).toHaveText("Configuração salva.");
    await shot("configuracao");
    await dialog.getByRole("button", { name: "Voltar aos alertas" }).click();
    await expect(dialog.getByTitle(justification)).toHaveCount(0);
    await dialog.getByRole("button", { name: "Configurar alertas" }).click();
    await dialog.getByLabel("Escopo").selectOption({ label: "Aurora Varejo S.A." });
    await expect(dialog.getByLabel("Ativar alertas")).not.toBeChecked();
    await expect(dialog.getByLabel("Antecedências em dias")).toHaveValue("14, 7, 0");
    await dialog.getByLabel("Ativar alertas").check();
    await dialog.getByRole("button", { name: "Salvar configuração" }).click();
    await expect(dialog.getByRole("status")).toHaveText("Configuração salva.");
    console.log("LIVE: validação e configuração de alertas por empresa persistem; desativar remove o alerta da lista.");

    await login("Compras Aurora", "/portal");
    await page.goto(contract);
    await expect(page.locator(".rule-detail").getByTitle(justification)).toBeVisible();
    await expect(page.getByRole("button", { name: "Datas manuais", exact: true })).toHaveCount(0);
    await login("Advogada", "/inicio");
    await page.goto(contract);
    await page.getByRole("button", { name: "Datas manuais", exact: true }).click();
    await dialog.getByRole("button", { name: "Remover data manual: Data-limite do aviso" }).click();
    await dialog.getByRole("button", { name: "Confirmar remoção" }).click();
    await expect(dialog.getByText("Data manual removida.")).toBeVisible();
    await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
    await expect(page.locator(".rule-detail").getByTitle(justification)).toHaveCount(0);
    const refreshedDeadlines = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/prazos" && response.ok());
    await page.goto(origin + "/prazos");
    await refreshedDeadlines;
    await expect(page.getByText("Vencidos", { exact: true })).toBeVisible();
    await expect(page.locator(".deadline-item").getByTitle(justification)).toHaveCount(0);
    const restored = await (await page.request.get(origin + "/api/prazos?horizonte=365")).json();
    assert.equal(restored.itens.find((row) => row.contract_id === target.contract_id)?.data_limite, target.data_limite);
    await page.goto(contract);
    for (const [field, label, date] of [
      ["inicio_vigencia", "Início da vigência", "2026-01-02"],
      ["termino_vigencia", "Fim da vigência", "2027-04-02"],
    ]) {
      await page.getByRole("button", { name: "Datas manuais", exact: true }).click();
      await dialog.getByLabel("Campo").selectOption(field);
      await dialog.getByLabel("Data", { exact: true }).fill(date);
      await justificationInput.fill(justification);
      await dialog.getByRole("button", { name: "Salvar data manual" }).click();
      await expect(dialog.getByText("Data manual salva.")).toBeVisible();
      await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
      const badge = page.locator(".detail-hero .subtitle").getByTitle(justification);
      await expect(badge).toBeVisible();
      await page.locator(".detail-actions").getByRole("button", { name: "Editar", exact: true }).click();
      await expect(dialog.getByLabel(new RegExp(label))).toBeDisabled();
      await dialog.getByRole("button", { name: "Cancelar", exact: true }).click();
      await page.getByRole("button", { name: "Datas manuais", exact: true }).click();
      await dialog.getByRole("button", { name: `Remover data manual: ${label}` }).click();
      await dialog.getByRole("button", { name: "Confirmar remoção" }).click();
      await expect(dialog.getByText("Data manual removida.")).toBeVisible();
      await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
      await expect(badge).toHaveCount(0);
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.locator(".mobile-tabs").getByRole("link", { name: "Prazos" })).toBeVisible();
    await page.getByRole("button", { name: /^Abrir alertas/ }).click();
    await expect(dialog).toBeVisible();
    await shot("alertas-mobile");
    console.log(`LIVE: três campos de data manual criados e removidos em ${target.code}; aviso visível no contrato, prazos e alertas; edição bloqueada para cliente; sino acessível em 390 px.`);
  } finally {
    await browser.close();
  }
});
