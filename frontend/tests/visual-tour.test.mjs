import assert from "node:assert/strict";
import { join } from "node:path";
import { test } from "node:test";
import { chromium, expect } from "@playwright/test";

const origin = process.env.KLAUZ_TOUR_TEST_URL;
const screenshots = process.env.KLAUZ_TOUR_SCREENSHOTS;
const captures = { 4: "01-fonte-inicial", 8: "02-envio-em-lote", 10: "03-comparacao", 19: "04-resposta-publicada" };
const storageKey = "klauz-visual-tour";

function reviewCase(name, run) {
  test(name, { skip: !origin, timeout: 30_000 }, async () => {
    assert.match(new URL(origin).hostname, /^(localhost|127\.0\.0\.1)$/);
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce" });
      await run(page);
    } finally {
      await browser.close();
    }
  });
}

reviewCase("sair da sessão cancela o tour mesmo durante uma troca de perfil", async (page) => {
  await page.request.post(origin + "/api/auth/login", { data: { email: "helena@klauz.demo", password: "klauz2026" } });
  await page.goto(origin + "/inicio");
  const logout = page.locator(".workspace-sidebar").getByRole("button", { name: "Sair", exact: true });
  await expect(logout).toBeVisible();
  let releaseLogin;
  const held = new Promise((resolve) => { releaseLogin = resolve; });
  let loginCalls = 0;
  await page.route("**/api/auth/login", async (route) => {
    loginCalls++;
    await held;
    await route.continue();
  });
  await page.getByRole("button", { name: "Iniciar demonstração", exact: true }).click();
  await page.getByRole("button", { name: "Restaurar e iniciar" }).click();
  await expect.poll(() => loginCalls).toBe(1);
  try {
    await logout.click();
    await expect.poll(() => page.evaluate((key) => sessionStorage.getItem(key), storageKey)).toBe(null);
  } finally {
    releaseLogin();
  }
  await expect(page).toHaveURL(origin + "/login");
  assert.equal((await page.request.get(origin + "/api/me")).status(), 401);
  await page.reload();
  await expect(page.getByRole("button", { name: "Iniciar demonstração", exact: true })).toBeVisible();
  await expect(page.locator(".tour-card")).toHaveCount(0);
  assert.equal(loginCalls, 1);
});

reviewCase("sair só do tour sincroniza o perfil exibido com o login em andamento", async (page) => {
  await page.request.post(origin + "/api/auth/login", { data: { email: "helena@klauz.demo", password: "klauz2026" } });
  await page.goto(origin + "/inicio");
  await expect(page.locator(".workspace-sidebar .user-pill")).toContainText("Helena");
  let releaseLogin;
  const held = new Promise((resolve) => { releaseLogin = resolve; });
  let loginCalls = 0;
  await page.route("**/api/auth/login", async (route) => {
    loginCalls++;
    await held;
    await route.continue();
  });
  await page.getByRole("button", { name: "Iniciar demonstração", exact: true }).click();
  await page.getByRole("button", { name: "Restaurar e iniciar" }).click();
  await expect.poll(() => loginCalls).toBe(1);
  const refreshed = page.waitForResponse((response) => response.url() === origin + "/api/me" && response.ok());
  try {
    await page.locator(".tour-card").getByRole("button", { name: "Sair", exact: true }).click();
    await expect(page.locator(".tour-card")).toHaveCount(0);
    await expect.poll(() => page.evaluate((key) => sessionStorage.getItem(key), storageKey)).toBe(null);
  } finally {
    releaseLogin();
  }
  const user = await (await refreshed).json();
  assert.equal(user.email, "admin@klauz.demo");
  await expect(page.locator(".app-shell")).toHaveAttribute("data-session-user", String(user.id));
  await expect(page.locator(".workspace-sidebar .user-pill")).toHaveText(user.name);
  assert.equal(loginCalls, 1);
});

async function restoreStep(page, index, data) {
  await page.goto(origin + "/login");
  await page.evaluate(({ key, index, data }) => sessionStorage.setItem(key, JSON.stringify({
    index, paused: true, complete: false, data,
  })), { key: storageKey, index, data });
  await page.reload();
}

reviewCase("a dúvida restaurada é aberta sem novo envio", async (page) => {
  let sends = 0;
  await page.route("**/api/questions", (route) => {
    if (route.request().method() === "POST") {
      sends++;
      return route.fulfill({ status: 500, json: { detail: "Envio duplicado" } });
    }
    return route.fulfill({ json: [{ id: 42, text: "Dúvida já enviada", status: "aberta" }] });
  });
  await restoreStep(page, 5, { contract: 1, questionId: 42 });
  await expect(page.locator(".tour-card [data-tour-phase]")).toHaveAttribute("data-tour-phase", "ready");
  await expect(page.getByRole("heading", { name: "Dúvida já enviada" })).toBeVisible();
  assert.equal(sends, 0);
});

reviewCase("tentar novamente envia nova pergunta após resposta parcial ou indisponível", async (page) => {
  let attempts = 0;
  await page.route("**/api/agent/ask", async (route) => {
    attempts++;
    if (attempts === 1) return route.fulfill({ json: {
      trace_id: 111, answer: "Resposta parcial", citations: [],
      verificacao: { status: "parcial", frases_sem_fonte: [] },
    } });
    if (attempts === 2) return route.fulfill({ status: 503, json: { detail: "Indisponível" } });
    return route.fulfill({ json: {
      trace_id: 112, answer: "O prazo é de 30 dias [[fonte:1]].", trace: [],
      citations: [{ id: "1", document_id: 1, document_title: "Contrato Alfa", page: 1, quote: "30 dias", quote_verified: true }],
      verificacao: { status: "verificada", frases_total: 1, frases_sem_fonte: [] },
    } });
  });
  await restoreStep(page, 4, { contract: 1 });
  const retry = page.getByRole("button", { name: "Tentar novamente" });
  await expect(retry).toBeVisible();
  await retry.click();
  await expect(page.locator(".tour-error")).toContainText("indisponível");
  await retry.click();
  await expect(page.locator(".tour-card [data-tour-phase]")).toHaveAttribute("data-tour-phase", "ready", { timeout: 20000 });
  assert.equal(attempts, 3);
  const state = await page.evaluate((key) => JSON.parse(sessionStorage.getItem(key)), storageKey);
  assert.equal(state.data.trace, 112);
});

reviewCase("sem publicação confirmada, a resposta do escritório não alega prazo novo", async (page) => {
  let sent;
  await page.route("**/api/questions/42/answer", (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ json: { status: "respondida" } });
  });
  await page.route("**/api/questions", (route) => route.fulfill({ json: [{
    id: 42, text: "Dúvida já enviada", status: sent ? "respondida" : "aberta", answer: sent?.answer,
  }] }));
  await restoreStep(page, 12, { contract: 1, questionId: 42 });
  await expect(page.locator(".tour-card [data-tour-phase]")).toHaveAttribute("data-tour-phase", "ready");
  await expect(page.locator(".library-question")).toContainText("Consulte a conclusão vigente");
  assert.doesNotMatch(sent.answer, /60/);
  assert.deepEqual(sent.evidence_ids, []);
});

test("o roteiro visual percorre a carteira local sem intervenção depois do início", { skip: !origin, timeout: 240_000 }, async () => {
  assert.match(new URL(origin).hostname, /^(localhost|127\.0\.0\.1)$/);
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce" });
    await page.goto(origin + "/login");
    await page.getByRole("button", { name: "Iniciar demonstração", exact: true }).click();
    await page.getByRole("button", { name: "Restaurar e iniciar" }).click();
    const card = page.locator(".tour-card");
    const seen = new Set();
    const stopAt = Date.now() + 210_000;
    while (Date.now() < stopAt) {
      const next = await card.locator(".tour-meta > span:last-child").textContent();
      const title = await card.locator("h2").textContent();
      const phase = await card.locator("[data-tour-phase]").getAttribute("data-tour-phase");
      if (phase === "error") throw new Error(`${next} ${await card.innerText()} at ${page.url()}`);
      if (title === "Demonstração concluída") break;
      if (phase === "ready" && !seen.has(next)) {
        seen.add(next);
        const profile = await card.locator(".tour-meta > span:first-child").textContent();
        console.log(`LIVE ${next} ${profile}: ${title} · ${new URL(page.url()).pathname}`);
        const file = captures[Number(next.split("/")[0])];
        if (screenshots && file) await page.screenshot({ path: join(screenshots, file + ".png") });
      }
      await new Promise((resolve) => setTimeout(resolve, 120));
    }
    await expect(card.getByRole("heading")).toHaveText("Demonstração concluída");
    assert.equal(seen.size, 19);
    const response = await page.request.get(origin + "/api/me");
    assert.equal((await response.json()).email, "compras@aurora.demo");
    console.log("LIVE: 19 etapas prontas, nenhuma pulada, sessão final Aurora.");
  } finally {
    await browser.close();
  }
});
