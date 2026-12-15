import {expect, test} from "@playwright/test";

test("the Pages root opens the guide and language links keep the step", async ({page}) => {
  await page.goto("./");
  await expect(page.getByRole("heading", {level:1})).toHaveText("Préparer la machine");
  await page.locator('nav a[href="#jobs"]').click();
  await page.getByRole("link",{name:"EN",exact:true}).click();
  await expect(page.getByRole("heading",{level:1})).toHaveText("Stop and retry a Job");
});

for (const lang of ["fr", "en"]) {
  for (const [section,count] of [["guided-tour",12],["workshop",6]] as const) {
    test(section + " / " + lang, async ({page}) => {
      test.setTimeout(60_000);
      const failures: string[] = [];
      page.on("pageerror", e => failures.push(e.message));
      page.on("response", r => {if (r.status() >= 400) failures.push(r.url());});
      await page.goto(section + "/?lang=" + lang);
      await expect(page.locator("html")).toHaveAttribute("lang",lang);
      await expect(page.locator("nav a")).toHaveCount(count);
      for (let i=0; i<count; i++) {
        await page.locator("nav a").nth(i).click();
        await expect(page.locator("nav a").nth(i)).toHaveAttribute("aria-current","page");
        await expect(page.locator("article button").first()).toHaveText(lang==="fr" ? "Copier" : "Copy");
        for (const graph of await page.locator(".mermaid").all()) await expect(graph.locator("svg")).toBeAttached();
        for (const img of await page.locator("article img").all()) {
          await expect.poll(() => img.evaluate(el => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
        }
        await page.setViewportSize({width:390,height:850});
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
        await page.setViewportSize({width:1280,height:800});
      }
      expect(failures).toEqual([]);
    });
  }
}
