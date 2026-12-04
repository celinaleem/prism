const { chromium } = require("playwright");
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.PRISM_BROWSER || undefined, headless: true
  });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.goto("http://127.0.0.1:" + (process.env.PRISM_PORT || 8765));
    await page.getByText("Apple Inc.", {exact:true}).waitFor();
    await page.locator(".ref").first().click();
    await page.locator("#quoted .hit").waitFor();
    await page.locator("#closeQuote").click();
    await page.locator("[data-tab=model]").click();
    const before = await page.locator("#modelProb").innerText();
    await page.locator("#product").fill("40");
    await page.waitForFunction(s => document.querySelector("#modelProb").innerText !== s, before);
    await page.locator("[data-tab=relations]").click();
    await page.locator("#edges svg").waitFor();
    await page.locator("[data-tab=sources]").click();
    await page.locator("#query").fill("메모리");
    await page.locator("#searchForm button").click();
    await page.waitForFunction(() => !document.querySelector("#hits").innerText.includes("E1 ·"));
    await page.locator("#upload").click();
    await page.locator("#name").fill("QA");
    await page.locator("#files").setInputFiles({name:"input.txt",mimeType:"text/plain",buffer:Buffer.from("2025년 매출 18억원")});
    await page.locator("#submit").click();
    await page.waitForFunction(() => document.querySelector("#company").textContent === "QA");
    if (!(await page.locator("#opinion").innerText()).includes("유보") || errors.length)
      throw Error(errors.join(",") || "판단 유보 확인 실패");
    console.log("PASS demo, evidence, model sliders, graph, search, upload, abstention");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });

