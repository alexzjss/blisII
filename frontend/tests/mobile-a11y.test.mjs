import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { test } from "node:test";
import AxeBuilder from "@axe-core/playwright";
import { chromium } from "@playwright/test";

const origin = process.env.KLAUZ_TEST_URL ?? "http://localhost:5173";
const upstream = process.env.KLAUZ_TEST_API;
const output = process.env.KLAUZ_SCREENSHOTS;

async function audit(page, name) {
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "best-practice"]).analyze();
  const severe = result.violations.filter(({ impact }) => ["serious", "critical"].includes(impact));
  console.log(`axe ${name}: ${severe.length} serious/critical; ${result.violations.length} total`);
  return severe.flatMap(({ id, nodes }) => nodes.map(({ target, failureSummary }) => [name, id, target, failureSummary]));
}

async function bridge(context) {
  if (!upstream) return;
  let unavailable = false;
  await context.route("**/api/**", async (route) => {
    if (unavailable) { await route.abort(); return; }
    const url = new URL(route.request().url());
    try {
      const response = await route.fetch({ url: new URL(url.pathname + url.search, upstream).href, maxRedirects: 0, timeout: 10_000 });
      await route.fulfill({ response });
    } catch (error) {
      unavailable = true;
      console.error(`API de demonstração indisponível: ${url.pathname} (${error.code ?? error.name})`);
      await route.abort().catch(() => {});
    }
  });
}

async function navigate(page, path) {
  await page.goto(new URL(path, origin).href);
  await page.locator("main h1").first().waitFor();
  await page.waitForLoadState("networkidle");
}

async function login(page, role) {
  await navigate(page, "/login");
  await page.getByRole("button", { name: new RegExp(role) }).click();
  await page.waitForURL(/\/(inicio|portal)$/);
  await page.locator("main h1").first().waitFor();
  await page.waitForLoadState("networkidle");
}

const variants = [
  { name: "claro", theme: "light" },
  { name: "escuro", theme: "dark" },
  { name: "alto-contraste", theme: "light", prefs: { contrast: "on" } },
  { name: "fonte-150", theme: "light", prefs: { font: "150" } },
];

async function mode(page, variant) {
  await page.evaluate(({ theme, prefs }) => {
    localStorage.setItem("klauz-theme", theme);
    localStorage.setItem("klauz-a11y", JSON.stringify(prefs ?? {}));
  }, variant);
}

async function capture(page, id) {
  await page.evaluate(() => document.activeElement?.blur());
  await page.screenshot({ path: join(output, `${id}.jpg`), quality: 79, animations: "disabled" });
}

test("layout mobile, axe e capturas com dados de demonstração", { timeout: 420_000 }, async () => {
  const browser = await chromium.launch();
  const failures = [];
  try {
    if (output) await mkdir(output, { recursive: true });
    const sizes = output ? [[360, 780], [390, 844], [1366, 900]] : [[390, 844], [1366, 900]];
    await Promise.all(sizes.map(async ([width, height]) => {
      const context = await browser.newContext({ viewport: { width, height }, ignoreHTTPSErrors: true, hasTouch: width < 780 });
      await bridge(context);
      const page = await context.newPage();
      await navigate(page, "/login");
      if (width !== 360) failures.push(...await audit(page, `login/${width}/claro`));
      await login(page, "Advogada Helena");
      await navigate(page, "/contratos");
      const contract = await page.locator('main .portfolio-table a[href^="/contratos/"]').first().getAttribute("href");
      assert.match(contract, /^\/contratos\/\d+$/);
      for (const variant of (width >= 780 ? variants.slice(0, 2) : variants)) {
        await mode(page, variant);
        for (const [name, path] of [["inicio", "/inicio"], ["contrato", contract], ["chat", "/chat"], ["prazos", "/prazos"]]) {
          await navigate(page, path);
          const id = `${name}-${width}x${height}-${variant.name}`;
          if (width !== 360) failures.push(...await audit(page, id));
          if (output && (width < 780 || variant.name === "claro")) await capture(page, id);
        }
      }
      if (width === 390) {
        await mode(page, { theme: "dark", prefs: { font: "150", contrast: "on" } });
        await page.setViewportSize({ width: 320, height: 780 });
        for (const path of ["/inicio", "/contratos", `${contract}?tab=documentos`, "/revisoes", "/fontes", "/envio-em-lote", "/prazos", "/duvidas", "/auditoria", "/qualidade", "/como-decide", "/exportar-dados", "/chat"]) {
          await navigate(page, path);
          const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
          if (overflow > 0) failures.push(["320px overflow", path, overflow]);
        }
        await page.keyboard.press("Alt+a");
        const panel = page.getByRole("dialog", { name: "Acessibilidade" });
        await panel.getByLabel("Tamanho do texto").selectOption("115");
        assert.equal(await page.locator("html").getAttribute("data-a11y-font"), "115");
        failures.push(...await audit(page, "painel de acessibilidade/320"));
        await page.keyboard.press("Escape");
        await page.keyboard.press("?");
        await page.getByRole("dialog", { name: "Atalhos do teclado" }).waitFor();
        await page.keyboard.press("Escape");
        await navigate(page, "/inicio");
        assert.equal(await page.locator("html").getAttribute("data-a11y-font"), "115");
        await page.getByRole("button", { name: "Mais" }).click();
        await page.getByRole("dialog", { name: "Mais opções" }).getByRole("link", { name: "Fontes e evidências" }).click();
        await page.waitForURL("**/fontes");
        await page.waitForFunction(() => document.activeElement?.tagName === "H1");
      }
      await context.close();

      const client = await browser.newContext({ viewport: { width, height }, ignoreHTTPSErrors: true, hasTouch: width < 780 });
      await bridge(client);
      const portal = await client.newPage();
      await login(portal, "Compras Aurora");
      for (const variant of (width >= 780 ? variants.slice(0, 2) : variants)) {
        await mode(portal, variant);
        await navigate(portal, "/portal");
        const id = `portal-aurora-${width}x${height}-${variant.name}`;
        if (width !== 360) failures.push(...await audit(portal, id));
        if (output && (width < 780 || variant.name === "claro")) await capture(portal, id);
      }
      await client.close();
    }));
    assert.deepEqual(failures, []);
  } finally { await browser.close(); }
});

test("contrato de voz: MediaRecorder → STT → pergunta → TTS", { timeout: 60_000 }, async () => {
  const browser = await chromium.launch({ args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
  try {
    const context = await browser.newContext({ ignoreHTTPSErrors: true, permissions: ["microphone"] });
    await bridge(context);
    const requests = [];
    await context.addInitScript(() => {
      HTMLMediaElement.prototype.play = function () {
        const audio = this;
        setTimeout(() => audio.dispatchEvent(new Event("ended")), 75);
        return Promise.resolve();
      };
    });
    await context.route("**/api/voz/status", (route) => route.fulfill({ json: { elevenlabs: true, voz: "teste" } }));
    await context.route("**/api/voz/stt", async (route) => {
      assert.match(route.request().headers()["content-type"], /^multipart\/form-data/);
      assert.match(route.request().postDataBuffer().toString("latin1"), /name="audio"; filename="gravacao\./);
      requests.push("stt");
      await route.fulfill({ json: { texto: "Qual é o prazo?" } });
    });
    const details = "Consulte o contrato. Contrato; Término. CT-AUR-002. CT-AUR-003; 14/01/2027. Evento; Data; Aviso. Renovação; junho; 30 dias.";
    await context.route("**/api/agent/ask", async (route) => {
      assert.equal(route.request().postDataJSON().question, "Qual é o prazo?");
      requests.push("ask");
      const answer = [
        "**Prazo simulado.** [[fonte:1]] Consulte o contrato.",
        "",
        "| Contrato | Término |",
        "| --- | ---: |",
        "CT-AUR-002",
        "| CT-AUR-003 | 14/01/2027 [[fonte:1]] |",
        "",
        "> | Evento | Data | Aviso |",
        "> | - | :- | --: |",
        "> | Renovação | junho | 30 dias |",
      ].join("\n");
      await route.fulfill({ json: { answer, citations: [] } });
    });
    await context.route("**/api/voz/tts", async (route) => {
      const text = route.request().postDataJSON().texto;
      assert.ok(["Prazo simulado.", details].includes(text));
      requests.push(text);
      await route.fulfill({ contentType: "audio/mpeg", body: Buffer.from("mock") });
    });
    const page = await context.newPage();
    await login(page, "Advogada Helena");
    await navigate(page, "/chat");
    await page.getByRole("button", { name: "Ler respostas" }).click();
    await page.getByRole("button", { name: "Usar microfone" }).click();
    const stop = page.getByRole("button", { name: "Ouvindo…" });
    await stop.waitFor();
    await page.waitForTimeout(600);
    const tts = page.waitForResponse((response) => response.url().endsWith("/api/voz/tts") && response.request().postDataJSON().texto === details);
    await stop.click();
    await tts;
    assert.equal(await page.getByRole("textbox", { name: "Sua pergunta" }).inputValue(), "Qual é o prazo?");
    assert.deepEqual(requests, ["stt", "ask", "Prazo simulado.", details]);
  } finally { await browser.close(); }
});
