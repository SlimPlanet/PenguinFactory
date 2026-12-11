import { expect, test } from "@playwright/test";

test("the approved feature creates a real PR with successful CI @github", async ({ page, request }, info) => {
  test.setTimeout(1_800_000);
  const title = `Workshop decimal addition ${crypto.randomUUID().slice(0, 8)}`;
  const resumeIssue = process.env.PENGUIN_LIVE_ISSUE;
  const expectedHead = process.env.PENGUIN_LIVE_HEAD;
  if (resumeIssue !== undefined) expect(resumeIssue).toMatch(/^[1-9]\d*$/);
  if (expectedHead !== undefined) expect(expectedHead).toMatch(/^[a-f0-9]{40}$/);
  const config = await (await request.get("api/config")).json() as
    { github: boolean; repository: string };
  expect(config.github).toBe(true);
  await page.goto("./#software-factory");
  if (resumeIssue === undefined) {
    await page.getByLabel("Title").fill(title);
    await page.getByLabel("Brief").fill(
      "Implement decimal addition only using the existing FastAPI router in src/penguin_calculator/operations.py. " +
      "POST /api/calculate accepts operation=add and signed decimal strings named left and right. " +
      "Return the exact value under result, preserving the larger number of digits after the decimal dot, " +
      "including zeros. The examples are 0.1 plus 0.2 -> 0.3, 1.20 plus 2.3 -> 3.50, and -2.5 plus 0.5 -> -2.0. " +
      "An invalid signed decimal such as abc plus 1 must give HTTP 422 with detail.code=invalid_decimal. " +
      "Use the engineering rules as references. The product owner approved the scale and error rules.",
    );
    await page.getByRole("button", { name: "Create GitHub card" }).click();
    await expect(page.getByRole("status")).toContainText("Created", { timeout: 60_000 });
    await page.screenshot({ path: info.outputPath("github-issue.png"), fullPage: true });
  }
  const readBoard = async () => {
    const response = await request.get("api/board", { timeout: 8000 }).catch(() => undefined);
    if (!response || [502, 503, 504].includes(response.status())) return undefined;
    expect(response.ok()).toBe(true);
    const cards = await response.json() as { id: string; status: string;
      content: { title: string; url: string; number: number };
      execution: { pull_number: number | null; head_sha: string | null } | null }[];
    return cards.find(item => resumeIssue === undefined
      ? item.content.title === title : item.content.number === Number(resumeIssue));
  };
  const specificationStates = resumeIssue === undefined ? ["To Review"]
    : ["To Review", "Ready", "Queued", "Coding", "Testing", "Review"];
  await expect.poll(async () => specificationStates.includes((await readBoard())?.status ?? ""),
    { timeout: 480_000, intervals: [15000] }).toBe(true);
  await page.getByRole("button", { name: "Refresh board" }).click();
  const specified = await readBoard();
  expect(specified).toBeDefined();
  const card = page.getByRole("article").filter({ hasText: specified?.content.title ?? title });
  await expect(card).toBeVisible();
  await page.screenshot({ path: info.outputPath("github-specification.png"), fullPage: true });
  // The trusted reviewer moves the named card to Ready in GitHub during this window.
  await expect.poll(async () => {
    const item = await readBoard();
    return item?.status === "Review" && (!expectedHead || item.execution?.head_sha === expectedHead);
  }, { timeout: 1_000_000, intervals: [15000] }).toBe(true);
  const reviewed = await readBoard();
  expect(reviewed?.execution?.pull_number).toBeGreaterThan(0);
  expect(reviewed?.execution?.head_sha).toMatch(/^[a-f0-9]{40}$/);
  const remote = await request.get(`api/board/${reviewed?.id}/pull`);
  expect(remote.ok()).toBe(true);
  const metadata = await remote.json() as { url: string; head_sha: string };
  expect(metadata.url).toBe(`${config.repository}/pull/${reviewed?.execution?.pull_number}`);
  expect(metadata.head_sha).toBe(reviewed?.execution?.head_sha);
  await page.getByRole("button", { name: "Refresh board" }).click();
  await expect(card.getByRole("link", { name: /Pull request/ })).toBeVisible();
  await page.screenshot({ path: info.outputPath("github-pr.png"), fullPage: true });
});
