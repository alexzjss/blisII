import assert from "node:assert/strict";
import { join } from "node:path";
import { test } from "node:test";
import { chromium, expect } from "@playwright/test";

const origin = process.env.KLAUZ_TOUR_TEST_URL;
const screenshots = process.env.KLAUZ_TOUR_SCREENSHOTS;
const captures = { 4: "01-fonte-inicial", 8: "02-envio-em-lote", 10: "03-comparacao", 19: "04-resposta-publicada" };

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
