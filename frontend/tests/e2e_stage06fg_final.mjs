import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { chromium } from "playwright";

const FRONTEND_URL = process.env.LUNARIS_FRONTEND_URL || "http://127.0.0.1:3000";
const SCRATCH_DIR =
  "C:\\Users\\shrih\\.gemini\\antigravity\\brain\\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\\scratch";
const SCREENSHOT_DIR = path.join(SCRATCH_DIR, "stage06fg_screenshots");
const REPORT_OUT = path.join(SCRATCH_DIR, "stage06fg_browser_metrics.json");

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

async function waitForLatestAcceptedJob(page, postUrlSubstring, timeoutMs = 150000) {
  const res = await page.waitForResponse(
    (r) => r.url().includes(postUrlSubstring) && r.request().method() === "POST",
    { timeout: 15000 }
  );
  if (res.status() >= 400) {
    throw new Error(`POST ${postUrlSubstring} returned HTTP ${res.status()}`);
  }
  const accepted = await res.json();
  const jobId = accepted.job_id;
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const st = await page.evaluate(async (jid) => {
      const r = await fetch(`http://127.0.0.1:8000/v1/jobs/${jid}`);
      return r.ok ? r.json() : null;
    }, jobId);
    if (st?.status === "COMPLETED") return st;
    if (st?.status === "FAILED" || st?.status === "CANCELLED") {
      throw new Error(`Job ${jobId} terminated in state ${st.status}: ${st.error || ""}`);
    }
    await page.waitForTimeout(300);
  }
  throw new Error(`Job ${jobId} did not finish within ${timeoutMs}ms`);
}

async function runStage06FGFinalAcceptance() {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
  });

  const consoleErrors = [];
  const failedHttp = [];
  const externalRequests = [];
  const screenshots = {};

  const snap = async (page, name) => {
    const p = path.join(SCREENSHOT_DIR, `${name}.png`);
    await page.screenshot({ path: p });
    screenshots[name] = p;
  };

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();

    page.on("console", (m) => {
      if (m.type() === "error") consoleErrors.push(m.text());
    });
    page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
    page.on("response", (r) => {
      if (r.status() >= 400) failedHttp.push(`${r.status()} ${r.url()}`);
    });
    page.on("request", (req) => {
      const url = req.url();
      if (
        !url.startsWith("http://127.0.0.1") &&
        !url.startsWith("http://localhost") &&
        !url.startsWith("data:") &&
        !url.startsWith("blob:")
      ) {
        externalRequests.push(url);
      }
    });

    await page.goto(FRONTEND_URL, { waitUntil: "networkidle", timeout: 30000 });
    await page.evaluate(() => localStorage.clear());
    await page.goto(FRONTEND_URL, { waitUntil: "networkidle", timeout: 30000 });
    await page.getByText("API READY").waitFor({ timeout: 15000 });

    await page.getByRole("button", { name: /Open Apollo 17 Demonstration/i }).click();
    await page.waitForURL(/\/workspace/, { timeout: 15000 });
    await page.getByText(/Mapped Candidates \(237\/237\)/).waitFor({ timeout: 45000 });

    await page.keyboard.press("2");
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "Mission", exact: true }).click();

    // 1. Verify Stage 06F Advanced Capabilities Card (0/6 operational + Stereo unavailable)
    await page.getByText(/Stage 06F\/06G Advanced Evidence & Audit/i).waitFor({ timeout: 10000 });
    await page.getByText(/0\/6 real capabilities active/i).waitFor({ timeout: 10000 });

    // Check real Apollo 17 height check (HEIGHT_EVIDENCE_UNAVAILABLE) + Synthetic non-lunar fixture
    await page.getByRole("button", { name: /Check Real Data/i }).click();
    await page.getByText(/HEIGHT_EVIDENCE_UNAVAILABLE:/).first().waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: /Synthetic Fixture/i }).click();
    await page.getByText(/SYNTHETIC NON-LUNAR/i).waitFor({ timeout: 10000 });
    await snap(page, "01_stage06f_capabilities_and_height");

    // 2. Exploratory Landing & Footprint
    await page.getByLabel("Scientific Gate Mode").selectOption("exploratory_mapped_only");
    const jobLand = waitForLatestAcceptedJob(page, "/landing");
    await page.getByRole("button", { name: /Run Landing Optimization/i }).click();
    await jobLand;
    await page.getByText(/Exploratory Mapped-Only Poses/i).waitFor({ timeout: 15000 });

    // 3. SIM tab -> Strict abstention + Exploratory MC + P(H ∪ U) label verified
    await page.getByRole("button", { name: "SIM", exact: true }).click();
    await page.getByLabel("Simulation Gate Mode").selectOption("exploratory_mapped_only");
    const tSim0 = performance.now();
    const jobSim = waitForLatestAcceptedJob(page, "/simulations");
    await page.getByRole("button", { name: /Run Conditional Touchdown Simulation/i }).click();
    await jobSim;
    const simMs = Math.round(performance.now() - tSim0);
    await page.getByText(/P\(H ∪ U\) Combined Exposure/).waitFor({ timeout: 20000 });
    await snap(page, "02_stage06fg_sim_union_notation");

    // 4. COMPARE tab -> Paired baselines + Scenario Save & Clone + 6-Point Presentation
    await page.getByRole("button", { name: "COMPARE", exact: true }).click();
    const jobCmp = waitForLatestAcceptedJob(page, "/comparisons");
    await page.getByRole("button", { name: /Run Paired Baseline Audit/i }).click();
    await jobCmp;
    await page.getByText(/Paired Baseline Comparison Results/).waitFor({ timeout: 15000 });

    await page.getByRole("button", { name: /Multi-Scenario/i }).click();
    await page.getByLabel("Scenario Snapshot Label").fill("Final Stage06G Snapshot");
    await page.getByRole("button", { name: /Save Scenario/i }).click();
    await page.getByText("Final Stage06G Snapshot").first().waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "Clone", exact: true }).first().click();
    await page.getByText(/\(Clone\)/).first().waitFor({ timeout: 10000 });

    await page.getByRole("button", { name: /6-Point Findings/i }).click();
    await page.getByText(/Centre-Point False Acceptance:/i).waitFor({ timeout: 5000 });
    await page.getByRole("button", { name: /Generate Mission Report/i }).click();
    await page.getByText(/Decision-Support Summary Ready/i).waitFor({ timeout: 10000 });
    await snap(page, "03_stage06g_compare_clone_report");

    // 5. Human Verification edit triggers STALE RESULT banner in Mission SIM tab cleanly!
    await page.getByRole("button", { name: "Review", exact: true }).first().click();
    const revBeforeText = await page.getByText(/Revision Timeline \(\d+\)/).textContent();
    const revBefore = Number((revBeforeText || "").match(/\((\d+)\)/)?.[1] || "1");
    await page.getByRole("button", { name: /Draw Missed Boulder/i }).click();
    const box = await page.getByTestId("regional-2d-canvas").boundingBox();
    if (!box) throw new Error("Canvas bounding box missing for polygon drawing");
    await page.mouse.click(box.x + box.width * 0.42, box.y + box.height * 0.42);
    await page.mouse.click(box.x + box.width * 0.45, box.y + box.height * 0.42);
    await page.mouse.click(box.x + box.width * 0.44, box.y + box.height * 0.45);
    await page.getByRole("button", { name: /Submit Polygon Revision/i }).click();
    await page.getByText(`Revision Timeline (${revBefore + 1})`).waitFor({ timeout: 30000 });

    await page.getByRole("button", { name: "Mission", exact: true }).click();
    await page.getByRole("button", { name: "SIM", exact: true }).click();
    await page.getByText(/STALE RESULT/i).waitFor({ timeout: 15000 });
    await snap(page, "04_stage06g_stale_result_after_edit");

    // 6. Export ZIP verified via Exports tab
    await page.getByRole("button", { name: "Exports", exact: true }).click();
    const jobExp = waitForLatestAcceptedJob(page, "/exports");
    await page.getByRole("button", { name: /Generate Scientific Export/i }).click();
    const expDone = await jobExp;
    const zipUrl = expDone.result?.zip_download_url;
    if (!zipUrl) throw new Error("Missing zip_download_url in export result");
    await page.getByText("Phase: COMPLETED", { exact: true }).waitFor({ timeout: 30000 });
    await snap(page, "05_stage06g_export_ready");

    // Restore clean rev_0000_ai_baseline demo state
    await page.getByRole("button", { name: "Review", exact: true }).first().click();
    const revRow = page
      .locator("div", { hasText: "#0 • rev_0000_ai_baseline" })
      .filter({ has: page.getByRole("button", { name: "Restore" }) })
      .last();
    if (await revRow.count()) {
      await revRow.getByRole("button", { name: "Restore" }).click();
      await page.getByText(`Revision Timeline (${revBefore + 2})`).waitFor({ timeout: 30000 });
    }

    // Wait briefly and ensure zero polling after terminal job
    await page.waitForTimeout(1000);
    const polls = [];
    page.on("request", (req) => {
      if (req.url().includes("/v1/jobs/")) polls.push(req.url());
    });
    await page.waitForTimeout(2500);

    const perf = await page.evaluate(() => {
      const m = performance.memory;
      return m ? { usedJSHeapMiB: Math.round((m.usedJSHeapSize / (1024 * 1024)) * 10) / 10 } : null;
    });

    const report = {
      browser: "chrome",
      version: browser.version(),
      stage06fgVerified: {
        advancedCapabilitiesMatrixShown: true,
        heightEvidenceUnavailableShown: true,
        syntheticHeightLabeled: true,
        unionNotationVerified: true,
        scenarioCloned: true,
        sixPointFindingsAndReportGenerated: true,
        staleResultBannerAfterHumanEdit: true,
        missionZipExportReady: true,
      },
      reliability: {
        postTerminalJobPollCount: polls.length,
        zeroExternalRequestsOffline: externalRequests.length === 0,
        consoleErrors,
        failedHttpResponses: failedHttp,
      },
      simRuntimeMs: simMs,
      memory: perf,
      screenshots,
      generatedUtc: new Date().toISOString(),
    };
    fs.writeFileSync(REPORT_OUT, JSON.stringify(report, null, 2), "utf8");
    console.log(JSON.stringify(report, null, 2));

    if (consoleErrors.length || failedHttp.length || externalRequests.length || polls.length > 0) {
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
  }
}

runStage06FGFinalAcceptance().catch((err) => {
  console.error("Stage 06FG Final Browser Acceptance Failed:", err);
  process.exit(1);
});
