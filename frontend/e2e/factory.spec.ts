import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const gateway = process.env.PENGUIN_GATEWAY ?? "http://127.0.0.1:8420";

test("dashboard and public workshop use the deployed frontend", async ({ page, request }, info) => {
  const infrastructure = await request.get("api/infrastructure");
  expect(infrastructure.ok()).toBe(true);
  const functions = await infrastructure.json() as { Name: string; NumberReady: number }[];
  expect(functions.map(entry => entry.Name)).toEqual(expect.arrayContaining([
    "embedding", "minilm", "llm", "penguin-dev", "penguin-po", "penguin-qa",
  ]));
  expect(functions.find(entry => entry.Name === "api")?.NumberReady).toBe(1);
  await page.goto("./");
  await expect(page.getByRole("heading", { name: "Penguin Factory" })).toBeVisible();
  await expect(page.getByRole("list").getByText("embedding", { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("dashboard.png"), fullPage: true });
  await page.getByRole("link", { name: "Open the workshop" }).click();
  await expect(page.getByRole("heading", { name: "Architecture and SlimFaaS" })).toBeVisible();
  await expect(page.locator(".mermaid svg")).toBeVisible();
  await page.screenshot({ path: info.outputPath("workshop.png"), fullPage: true });
});

test("documents are deduplicated and retrieved with source provenance", async ({ page, request }, info) => {
  const filename = `calculator-rules-${crypto.randomUUID().slice(0, 8)}.md`;
  const content = await readFile("../workshop/fixtures/calculator-engineering.md");
  await page.goto("./#knowledge-base");
  const input = page.getByLabel("Architecture document");
  for (let upload = 0; upload < 2; upload += 1) {
    await input.setInputFiles({ name: filename, mimeType: "text/markdown", buffer: content });
    await page.getByRole("button", { name: "Upload document" }).click();
    await expect(input).toHaveValue("");
  }
  await expect.poll(async () => {
    const response = await request.post(`${gateway}/function/manager/tick`);
    // A scheduled Manager replica may be shutting down between discovery and the tick.
    if ([502, 503].includes(response.status())) return false;
    await expect(response).toBeOK();
    const docs = await (await request.get("api/documents")).json() as
      { id: string; name: string; indexed: number; fragments: number }[];
    const matching = docs.filter(doc => doc.name === filename);
    return matching.length === 1 && matching[0].indexed === matching[0].fragments
      && matching[0].indexed > 0;
  }, { timeout: 90_000, intervals: [1000, 2500, 5000] }).toBe(true);
  await page.getByRole("button", { name: "Fragments", exact: true }).last().click();
  await expect(page.getByRole("heading", { name: "Document fragments" })).toBeVisible();
  await page.getByRole("searchbox", { name: "Search documents" }).fill("decimal strings and division by zero");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByText(/Division by zero returns an explicit typed error/).first()).toBeVisible();
  await page.screenshot({ path: info.outputPath("knowledge.png"), fullPage: true });
  const doc = (await (await request.get("api/documents")).json() as { id: string; name: string }[])
    .find(item => item.name === filename);
  expect(doc).toBeDefined();
  const response = await request.delete(`api/documents/${doc?.id}`);
  expect(response.status()).toBe(204);
});

test("the embedding worker and MiniLM sleep, wake, and sleep again", async ({ request, page }, info) => {
  async function replicas() {
    const functions = await (await request.get(`${gateway}/status-functions`, { timeout: 5000 })).json() as
      { Name: string; NumberReady: number; NumberRequested: number }[];
    return ["embedding", "minilm"].map(name => {
      const entry = functions.find(item => item.Name === name);
      return [entry?.NumberRequested, entry?.NumberReady];
    });
  }
  await expect.poll(replicas, { timeout: 75_000 }).toEqual([[0, 0], [0, 0]]);
  const direct = await request.post(`${gateway}/function/minilm/v1/embeddings`, {
    data: { model: "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", input: "sleep then wake" },
    timeout: 85_000,
  });
  expect(direct.ok()).toBe(true);
  const query = (await direct.json()).data[0].embedding;
  expect(query).toHaveLength(384);
  await expect.poll(replicas).toEqual([[0, 0], [1, 1]]);
  let vector: number[] = [];
  await expect.poll(async () => {
    try {
      const wake = await request.post(`${gateway}/function/embedding/embed`, {
        data: { text: "sleep then wake" }, timeout: 8000,
      });
      if (!wake.ok()) return `HTTP ${wake.status()} ${await wake.text()}`;
      vector = (await wake.json() as { vector: number[] }).vector;
      return "ok";
    } catch (error) {
      return String(error);
    }
  }, { timeout: 85_000, intervals: [500, 1000, 2000], message: "SlimFaaS must route to the waking worker" }).toBe("ok");
  expect(vector).toEqual(query);
  expect(vector.some(value => Math.abs(value) > 0.0001)).toBe(true);
  await expect.poll(async () => (await replicas()).every(([, ready]) => ready && ready > 0)).toBe(true);
  await page.goto("./#infrastructure");
  await expect(page.getByRole("list").getByText("embedding", { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("infrastructure.png"), fullPage: true });
  await expect.poll(replicas, { timeout: 75_000 }).toEqual([[0, 0], [0, 0]]);
});

test("A2A groups the PO draft, developer question and revision by context", async ({ page }) => {
  test.skip(!process.env.PENGUIN_TEST_A2A, "Run verify-collaboration.py to populate the conversation.");
  await page.goto("./#chat");
  const conversation = page.locator(".conversation").filter({ hasText: "Developer → PO · Question" }).first();
  await expect(conversation.locator("article strong")).toHaveText([
    "Manager → PO · Draft", "Developer → PO · Question", "PO → Developer · Revision",
  ]);
  await expect(conversation.locator("article").nth(1).locator("p").first()).not.toBeEmpty();
  await expect(page.getByText("QA → Developer · Correction", { exact: true }).first()).toBeVisible();
});

test("AG-UI streams a grounded document answer @llm", async ({ page }, info) => {
  await page.goto("./#chat");
  await page.getByRole("textbox", { name: "Message" }).fill(
    "Use search_documents to find the calculator rule for division by zero, and cite the file.",
  );
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("search_documents", { exact: true }).first()).toBeVisible({ timeout: 180_000 });
  await expect(page.locator(".chat__answer").first()).toContainText(/division|zero/i, { timeout: 180_000 });
  await expect(page.getByRole("button", { name: "Send", exact: true })).toBeEnabled({ timeout: 120_000 });
  await page.screenshot({ path: info.outputPath("chat.png"), fullPage: true });
});
