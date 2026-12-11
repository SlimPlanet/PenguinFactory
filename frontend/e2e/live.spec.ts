import { expect, test } from "@playwright/test";

test("the approved feature creates a real PR with successful CI @github", async ({ page, request }, info) => {
  test.setTimeout(1_800_000);
  const title = `Workshop decimal addition ${crypto.randomUUID().slice(0, 8)}`;
  const config = await (await request.get("api/config")).json() as
    { github: boolean; repository: string };
  expect(config.github).toBe(true);
  await page.goto("./#software-factory");
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Brief").fill(
    "Give two signed decimal string operands, call Decimal addition and return an exact decimal string. " +
    "For 0.1 and 0.2, expect 0.3. Constraints and acceptance checks must come from the engineering rules.",
  );
  await page.getByRole("button", { name: "Create GitHub card" }).click();
  await expect(page.getByRole("status")).toContainText("Created", { timeout: 60_000 });
  await page.screenshot({ path: info.outputPath("github-issue.png"), fullPage: true });
  const readBoard = async () => {
    const response = await request.get("api/board");
    expect(response.ok()).toBe(true);
    const cards = await response.json() as { content: { title: string; url: string }; status: string;
      execution: { pull_number: number | null; head_sha: string | null } | null }[];
    return cards.find(item => item.content.title === title);
  };
  await expect.poll(async () => (await readBoard())?.status, { timeout: 480_000, intervals: [15000] })
    .toBe("To Review");
  await page.getByRole("button", { name: "Refresh board" }).click();
  const card = page.getByRole("article").filter({ hasText: title });
  await expect(card).toBeVisible();
  await page.screenshot({ path: info.outputPath("github-specification.png"), fullPage: true });
  // The trusted reviewer moves the named card to Ready in GitHub during this window.
  await expect.poll(async () => (await readBoard())?.status, { timeout: 1_000_000, intervals: [15000] })
    .toBe("Review");
  const reviewed = await readBoard();
  expect(reviewed?.execution?.pull_number).toBeGreaterThan(0);
  expect(reviewed?.execution?.head_sha).toMatch(/^[a-f0-9]{40}$/);
  const remote = await request.get(config.repository.replace("github.com", "api.github.com/repos") +
    `/pulls/${reviewed?.execution?.pull_number}`);
  expect(remote.ok()).toBe(true);
  expect((await remote.json() as { head: { sha: string } }).head.sha).toBe(reviewed?.execution?.head_sha);
  await page.getByRole("button", { name: "Refresh board" }).click();
  await expect(card.getByRole("link", { name: /Pull request/ })).toBeVisible();
  await page.screenshot({ path: info.outputPath("github-pr.png"), fullPage: true });
});
