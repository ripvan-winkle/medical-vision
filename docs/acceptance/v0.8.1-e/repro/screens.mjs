const { readFile, writeFile } = await import("node:fs/promises");
const work = (await readFile("/tmp/vision-e-supp-current", "utf8")).trim();
const mode = (await readFile(work + "/browser-mode", "utf8")).trim();
const site = "http://vision-v081-e-supp.localhost:15180";
const f = JSON.parse(await readFile(work + "/fixtures.json", "utf8"));
const previous = await readFile(work + "/space", "utf8").catch(() => "");
const task = await taskSpace(previous ? Number(previous) : "v081-e-supplement");
const page = task.page("p1");
if (!previous) await writeFile(work + "/space", String(task.spaceId));

const assert = (ok, message) => {
  if (!ok) throw new Error(message);
};
const button = (name) => 'loc=role:button[name="' + name + '"]';
const link = (name) => 'loc=role:link[name="' + name + '"]';
const runPath = (fixture) => site + "/runs/" + fixture.run;
const savedPath = (index) =>
  runPath(f.workspace) + "/history/" + f.workspace["v" + index];
const widthOfMode =
  mode.endsWith("mobile") || mode === "missing" || mode === "recover"
    ? 390
    : 1440;

async function viewport(width) {
  await page.cdp("Emulation.setDeviceMetricsOverride", {
    width,
    height: width === 390 ? 844 : 900,
    deviceScaleFactor: 1,
    mobile: width === 390,
  });
}

async function waitLayout(width) {
  await page.waitForFunction(
    (width) => {
      const layout = document.querySelector(".app-main-layout");
      if (
        !layout ||
        innerWidth !== width ||
        document.documentElement.scrollWidth > width
      )
        return false;
      const margin = parseFloat(getComputedStyle(layout).marginLeft);
      return width === 390
        ? layout.classList.contains("app-main-layout-mobile") && margin < 1
        : !layout.classList.contains("app-main-layout-mobile") && margin > 200;
    },
    width,
    { timeout: 10000 },
  );
}

async function visibleText(selector, phrases) {
  await page.waitForFunction(
    ({ selector, phrases }) => {
      const node = document.querySelector(selector);
      return Boolean(
        node &&
        node.getBoundingClientRect().height > 0 &&
        phrases.every((s) => node.innerText.includes(s)),
      );
    },
    { selector, phrases },
    { timeout: 10000 },
  );
}

async function focusView(selector) {
  await page.evaluate((selector) => {
    document
      .querySelector(selector)
      ?.scrollIntoView({ block: "center", behavior: "instant" });
  }, selector);
}

async function shot(name, width) {
  const actual = await page.evaluate(() => innerWidth);
  assert(actual === width, "viewport changed before " + name);
  await page.screenshot({ path: work + "/" + name + "-" + width + ".png" });
  console.log(name, width);
}

async function openReview() {
  await page.click(button("开始人工复核"), {
    label: "Open the synthetic manual review",
  });
  await page.waitForSelector(".review-finding");
  await page.waitForSelector(button("保存版本"));
}

async function login() {
  const user = JSON.parse(await readFile(work + "/user.json", "utf8"));
  await page.goto(site + "/login");
  await page.waitForSelector('input[autocomplete="username"]');
  await page.fill('input[autocomplete="username"]', user.username);
  await page.fill('input[autocomplete="current-password"]', user.password);
  await page.click(button("进入影像工作台"), {
    label: "Sign in to synthetic E account",
  });
  await page.waitForSelector(link("查看全部记录"));
}

async function emptyAndEvaluation(width) {
  await page.waitForSelector(button("查看报告（选择版本）"));
  await page.click(button("查看报告（选择版本）"), {
    label: "Check report with no saved revision",
  });
  await visibleText(".revision-shortcuts", ["请先保存正式版本，再打开报告"]);
  assert(
    !(await page.evaluate(() =>
      Boolean(document.querySelector(".vision-report-dialog")),
    )),
    "empty version unexpectedly opened a report",
  );
  await page.waitForFunction(
    () => {
      const panel = document
        .querySelector(".revision-shortcuts")
        ?.closest(".ant-popover");
      return panel && Number(getComputedStyle(panel).opacity) === 1;
    },
    undefined,
    { timeout: 10000 },
  );
  await shot("P53-empty", width);
  await page.click(button("查看报告（选择版本）"), {
    label: "Close the empty report menu",
  });

  await page.waitForFunction(
    () => {
      const panel = document.querySelector(".revision-shortcuts");
      return !panel || panel.getBoundingClientRect().height === 0;
    },
    undefined,
    { timeout: 10000 },
  );
  await page.click(".research-status > details > summary", {
    label: "Open the evaluation and source details",
  });
  await visibleText(".research-status", [
    "来源：本地测试替身",
    "工程忠实性",
    "医学评价：未验证",
  ]);
  await focusView(".research-status");
  await shot("P18-evaluation", width);
  await page.click(".research-status > details > summary", {
    label: "Close the evaluation details",
  });
}

async function review(width) {
  const firstFinding = ".review-finding";
  const firstComparison = ".review-finding .review-compare";
  await page.goto(runPath(f.empty));
  await waitLayout(width);
  await emptyAndEvaluation(width);
  await openReview();

  const layout = await page.evaluate(() => ({
    image: document.querySelector(".research-main").getBoundingClientRect().top,
    review: document.querySelector(".review-finding").getBoundingClientRect()
      .top,
    ratings: [...document.querySelectorAll(".review-opinions")].map((field) =>
      [...field.querySelectorAll("input")].map((input) => input.value),
    ),
    note: Boolean(document.querySelector("#review-note")),
    save: [...document.querySelectorAll("button")].some(
      (b) => b.innerText === "保存版本",
    ),
  }));
  assert(
    layout.image < layout.review &&
      layout.ratings.length === 5 &&
      layout.ratings.every((row) => row.length === 4) &&
      layout.note &&
      layout.save,
    "incomplete review structure",
  );
  await focusView(firstFinding);
  await shot("P27-review", width);
  await focusView("#review-note");
  await shot("P27-note", width);

  await focusView(firstFinding);
  await page.click('input[name="opinion-E1"][value="存疑"]', {
    label: "Choose a doubtful opinion",
  });
  await page.waitForSelector('#review-reason-E1[aria-required="true"]');
  await focusView("#review-reason-E1");
  await page.fill("#review-reason-E1", "合成存疑理由，用于核验本项输入。");
  await shot("P28-reason", width);

  await page.click(".review-finding .review-compare > summary >> nth=0", {
    label: "Open machine and human comparison",
  });
  await page.waitForSelector("#review-edit-E1");
  const comparison = await page.evaluate(() => {
    const [machine, human] = document.querySelector(
      ".review-compare-columns",
    ).children;
    const a = machine.getBoundingClientRect(),
      b = human.getBoundingClientRect();
    return {
      parallel: Math.abs(a.y - b.y) < 5 && b.x > a.x,
      stacked: b.y >= a.bottom - 2,
      machine: machine.innerText.includes("机器原稿（只读）"),
    };
  });
  assert(
    comparison.machine &&
      (width === 390 ? comparison.stacked : comparison.parallel),
    "unexpected comparison arrangement",
  );
  await focusView(firstComparison);
  await shot("P29-compare", width);

  const text = "合成人工正文编辑，视口 " + width;
  await focusView("#review-edit-E1");
  await page.fill("#review-edit-E1", text);
  await visibleText(".research-status", ["人工草稿未同步"]);
  await page.waitForSelector(button("同步草稿"));
  await shot("P30-edit", width);
  await focusView(".research-status");
  await shot("P30-unsynced", width);

  await page.click(button("同步草稿"), {
    label: "Synchronize the synthetic review draft",
  });
  await visibleText(".research-status", [
    "草稿已同步，未代表正式保存",
    "尚无正式版本",
  ]);
  await focusView(".research-status");
  await shot("P31-synced", width);
  await focusView("#review-note");
  await page.fill("#review-note", "检查适用性核验 " + width);
  await visibleText(".research-status", ["人工草稿未同步"]);
  await page.click('loc=role:tab[name="待核对"]', {
    label: "See machine Check scope during draft editing",
  });
  const check = '[role=tabpanel][aria-label="待核对"]';
  await visibleText(check, [
    "不适用于人工草稿",
    "正式版本检查另行执行",
    "解释正文含数字",
  ]);
  await focusView(check);
  await shot("P32-stale-check", width);
  await page.click('loc=role:tab[name="人工复核"]', {
    label: "Return to preserved edits",
  });
  assert(
    await page.evaluate(
      (value) => document.querySelector("#review-edit-E1").value === value,
      text,
    ),
    "tab switch lost unsynced text",
  );
}

async function dirtyReportGuard(width) {
  await page.goto(runPath(f.workspace));
  await waitLayout(width);
  await page.waitForSelector(button("开始人工复核"));
  await openReview();
  await focusView("#review-note");
  const note = "保留的合成未同步备注 " + width;
  await page.fill("#review-note", note);
  await page.evaluate(() =>
    document
      .querySelector(".app-content")
      .scrollTo({ top: 0, behavior: "instant" }),
  );
  await page.click(button("查看报告（选择版本）"), {
    label: "Request saved report with unsynced edits",
  });
  const report =
    'a[href="/runs/' +
    f.workspace.run +
    "/history/" +
    f.workspace.v1 +
    '/report"]';
  await page.waitForSelector(report);
  await page.click(report, { label: "Open explicit saved version" });
  const guard = '[role=dialog][aria-label="切换历史前处理草稿"]';
  await page.waitForSelector(guard);
  await focusView(guard);
  await shot("P53-draft-guard", width);
  await page.click(guard + " button >> nth=2", {
    label: "Cancel and keep the local draft",
  });
  assert(
    await page.evaluate(
      (note) => document.querySelector("#review-note")?.value === note,
      note,
    ),
    "report guard dropped unsynced draft",
  );
}

async function selectBoundReport(index) {
  await page.goto(savedPath(index) + "/report");
  await page.waitForSelector("#report-attempt");
  assert(
    await page.evaluate(() => !document.querySelector("#report-attempt").value),
    "report has implicitly selected Check",
  );
  await page.selectOption("#report-attempt", f.workspace["c" + index]);
  await page.click(button("打开报告预览"), {
    label: "Apply the explicit saved Check",
  });
}

async function longReport() {
  await viewport(1440);
  await selectBoundReport(2);
  await waitLayout(1440);
  await visibleText(".report-print-content", [
    "固定报告 · 人工 v2",
    "使用限制",
  ]);
  await page.waitForFunction(
    () => {
      const buttons = [
        ...document.querySelectorAll(".report-output-actions button"),
      ];
      const print = buttons.find((button) =>
        button.innerText.includes("另存 PDF"),
      );
      return (
        document.querySelector(".report-image")?.naturalWidth === 360 &&
        print &&
        !print.disabled
      );
    },
    undefined,
    { timeout: 10000 },
  );
  const content = await page.evaluate(() => {
    const body = document.querySelector(
      ".vision-report-dialog .ant-modal-body",
    );
    const footer = document.querySelector(
      ".vision-report-dialog .ant-modal-footer",
    );
    body.scrollTop = body.scrollHeight;
    return {
      scroll: body.scrollTop,
      height: body.scrollHeight,
      viewport: body.clientHeight,
      footer: footer.getBoundingClientRect().bottom,
      windowHeight: innerHeight,
    };
  });
  assert(
    content.scroll > 0 &&
      content.height > content.viewport &&
      content.footer <= content.windowHeight,
    "long report body or fixed export footer unavailable",
  );
  await shot("P52-long-report-bottom", 1440);
}

async function reports() {
  await viewport(390);
  await page.goto(runPath(f.workspace));
  await waitLayout(390);
  await page.waitForSelector(button("历史"));
  await page.click(button("历史"), {
    label: "Open saved version history at narrow width",
  });
  await page.waitForSelector(link("人工 v1"));
  await page.waitForSelector(link("人工 v2"));
  await shot("P50-history-menu", 390);
  await page.click(link("人工 v1"), {
    label: "Open the older read only version",
  });
  await visibleText(".report-history-layout", [
    "历史版本 · 人工 v1",
    "历史版本只读",
  ]);
  await page.waitForFunction(
    () =>
      document.querySelector(".image-window img")?.naturalWidth === 360 &&
      document.querySelectorAll(".research-evidence").length === 5,
    undefined,
    { timeout: 10000 },
  );
  assert(
    await page.evaluate(() => !document.querySelector("#review-note")),
    "history exposed draft input",
  );
  await shot("P51-history-readonly", 390);
  await focusView('[aria-label="历史固定五项证据"]');
  await shot("P51-history-five", 390);

  await longReport();

  for (const width of [1440, 390]) {
    await viewport(width);
    await dirtyReportGuard(width);
  }
}

if (
  mode !== "finish" &&
  (!previous || (await page.url()).startsWith(site + "/login"))
) {
  await login();
}
if (mode === "review-desktop" || mode === "review-mobile") {
  await viewport(widthOfMode);
  await review(widthOfMode);
} else if (mode === "reports") {
  await reports();
} else if (mode === "settled-calibration") {
  for (const width of [1440, 390]) {
    await viewport(width);
    await page.goto(runPath(f.empty));
    await waitLayout(width);
    await emptyAndEvaluation(width);
  }
  await longReport();
} else if (mode === "missing") {
  await viewport(390);
  await selectBoundReport(2);
  await waitLayout(390);
  await visibleText(".report-print-content", ["报告影像不可用"]);
  await focusView(".report-print-content [role=status]");
  assert(
    await page.evaluate(() => !document.querySelector(".report-image")),
    "missing study image is still displayed",
  );
  await shot("P60-missing-image", 390);
  await writeFile(
    work + "/missing-binding",
    await page.evaluate(
      () => document.querySelector(".report-json-preview pre").textContent,
    ),
  );
} else if (mode === "recover") {
  await viewport(390);
  await waitLayout(390);
  await page.click(button("重试报告影像"), {
    label: "Recover the original report image",
  });
  await page.waitForFunction(
    () => document.querySelector(".report-image")?.naturalWidth === 360,
    undefined,
    { timeout: 10000 },
  );
  const recovered = await page.evaluate(
    () => document.querySelector(".report-json-preview pre").textContent,
  );
  assert(
    recovered === (await readFile(work + "/missing-binding", "utf8")),
    "retry changed the saved report binding",
  );
  await focusView(".report-image");
  await shot("P60-image-recovered", 390);
} else if (mode === "finish") {
  await task.finish({ keep: [] });
} else {
  throw new Error("Unsupported browser task");
}
