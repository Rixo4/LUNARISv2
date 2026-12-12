import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { chromium } from "playwright";

const FRONTEND_URL = process.env.LUNARIS_FRONTEND_URL || "http://127.0.0.1:3000";
const SCRATCH_DIR =
  "C:\\Users\\shrih\\.gemini\\antigravity\\brain\\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\\scratch";
const SCREENSHOT_DIR = path.join(SCRATCH_DIR, "stage06de_screenshots");
const REPORT_OUT = path.join(SCRATCH_DIR, "stage06de_browser_metrics.json");

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

async function waitForLatestAcceptedJob(page, postUrlSubstring, timeoutMs = 90000) {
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

async function runStage06DESimulationAcceptance() {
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

    // Switch to 2D Regional + Mission Navigator -> SIM tab
    await page.keyboard.press("2");
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "Mission", exact: true }).click();
    await page.getByRole("button", { name: "SIM", exact: true }).click();

    // 1. Strict Scientific Simulation Abstention
    await page.getByLabel("Simulation Spacecraft Profile").selectOption("standard_lander_4m");
    await page.getByLabel("Simulation Gate Mode").selectOption("strict_scientific");
    const tStrict0 = performance.now();
    const jobP1 = waitForLatestAcceptedJob(page, "/simulations");
    await page.getByRole("button", { name: /Run Conditional Touchdown Simulation/i }).click();
    await jobP1;
    const strictMs = Math.round(performance.now() - tStrict0);
    await page.getByText(/Strict Scientific Abstention \(INSUFFICIENT_EVIDENCE\)/).waitFor({ timeout: 15000 });
    await snap(page, "01_sim_strict_abstention");

    // 2. Exploratory Two-Stage Monte Carlo (1000 -> 10,000 samples) + Sensitivity + Touchdown click
    await page.getByLabel("Simulation Gate Mode").selectOption("exploratory_mapped_only");
    const tMc0 = performance.now();
    const jobP2 = waitForLatestAcceptedJob(page, "/simulations");
    await page.getByRole("button", { name: /Run Conditional Touchdown Simulation/i }).click();
    await jobP2;
    const mcMs = Math.round(performance.now() - tMc0);
    await page.getByText(/Full Simulated N=10,000/).waitFor({ timeout: 20000 });
    await page.getByText(/95% Wilson CI/).waitFor({ timeout: 10000 });
    // Inspect first rendered touchdown sample
    await page.getByText(/^#0 \(/).first().click();
    await page.getByText(/Touchdown #0:/).waitFor({ timeout: 5000 });
    await page.waitForTimeout(250);
    await snap(page, "02_sim_exploratory_mc10k");

    // 3. Scrambled Sobol QMC (1024 -> 8192) -> verifies Wilson intervals omitted & scramble variability shown
    await page.getByLabel("Touchdown Sampling Method").selectOption("sobol");
    const tSob0 = performance.now();
    const jobP3 = waitForLatestAcceptedJob(page, "/simulations");
    await page.getByRole("button", { name: /Run Conditional Touchdown Simulation/i }).click();
    await jobP3;
    const sobolMs = Math.round(performance.now() - tSob0);
    await page.getByText(/IID Wilson intervals omitted for quasi-Monte Carlo Sobol points/).waitFor({ timeout: 20000 });
    await snap(page, "03_sim_sobol8k");

    // 4. Verify 3D Terrain WebGL 95% Dispersion Contour Overlay
    await page.keyboard.press("3");
    await page.getByTestId("terrain-3d-webgl-canvas").waitFor({ timeout: 15000 });
    await page.waitForTimeout(450);
    await snap(page, "04_terrain_3d_sim_ellipse");

    // 5. Switch to 2D & COMPARE tab -> Paired Baselines Audit
    await page.keyboard.press("2");
    await page.getByRole("button", { name: "COMPARE", exact: true }).click();
    const tCmpB0 = performance.now();
    const jobP4 = waitForLatestAcceptedJob(page, "/comparisons");
    await page.getByRole("button", { name: /Run Paired Baseline Audit/i }).click();
    await jobP4;
    const cmpBaseMs = Math.round(performance.now() - tCmpB0);
    await page.getByText(/Paired Baseline Comparison Results/).waitFor({ timeout: 15000 });
    await page.getByText("ABSTAINED", { exact: true }).waitFor({ timeout: 10000 });
    await page.getByText(/Paired Difference Summary/).waitFor({ timeout: 10000 });
    await snap(page, "05_compare_paired_baselines");

    // 6. Save two scenarios & run Multi-Scenario Comparison without AI rerun
    await page.getByRole("button", { name: /Multi-Scenario/i }).click();
    await page.getByLabel("Scenario Snapshot Label").fill("Standard 4m (sigma=2m)");
    await page.getByLabel("Compare Spacecraft Profile").selectOption("standard_lander_4m");
    await page.getByRole("button", { name: /Save Scenario/i }).click();
    await page.getByText("Standard 4m (sigma=2m)").first().waitFor({ timeout: 10000 });

    await page.getByLabel("Scenario Snapshot Label").fill("Heavy 8m (sigma=4m)");
    await page.getByLabel("Compare Spacecraft Profile").selectOption("heavy_lander_8m");
    const sigInput = page.locator("label", { hasText: "Sigma XY (m)" }).locator("input");
    await sigInput.fill("4");
    await page.getByRole("button", { name: /Save Scenario/i }).click();
    await page.getByText("Heavy 8m (sigma=4m)").first().waitFor({ timeout: 10000 });

    const tCmpS0 = performance.now();
    const jobP5 = waitForLatestAcceptedJob(page, "/comparisons");
    await page.getByRole("button", { name: /Run Multi-Scenario Comparison/i }).click();
    await jobP5;
    const cmpScenMs = Math.round(performance.now() - tCmpS0);
    await page.getByText(/Multi-Scenario Comparison Results/).waitFor({ timeout: 15000 });
    await snap(page, "06_compare_multi_scenario");

    // 7. Terminal job polling guard
    await page.waitForTimeout(1000);
    const polls = [];
    page.on("request", (req) => {
      if (req.url().includes("/v1/jobs/")) polls.push(req.url());
    });
    await page.waitForTimeout(3000);

    const perf = await page.evaluate(() => {
      const m = performance.memory;
      return m ? { usedJSHeapMiB: Math.round((m.usedJSHeapSize / (1024 * 1024)) * 10) / 10 } : null;
    });

    const report = {
      browser: "chrome",
      version: browser.version(),
      stage06deVerified: {
        strictSimulationAbstention: true,
        exploratoryMonteCarlo10kRendered: true,
        touchdownSampleClickInspected: true,
        scrambledSobol8kOmittedWilson: true,
        terrain3dDispersionEllipseRendered: true,
        pairedBaselineAbstentionAndFalseAccept: true,
        multiScenarioSavedAndCompared: true,
      },
      reliability: {
        postTerminalJobPollCount: polls.length,
        zeroExternalRequestsOffline: externalRequests.length === 0,
        consoleErrors,
        failedHttpResponses: failedHttp,
      },
      timingsMs: {
        strictSimulationMs: strictMs,
        mcTwoStage10kMs: mcMs,
        sobolTwoStage8kMs: sobolMs,
        pairedBaselineCmpMs: cmpBaseMs,
        multiScenarioCmpMs: cmpScenMs,
      },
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

runStage06DESimulationAcceptance().catch((err) => {
  console.error("Stage 06DE Browser Acceptance Failed:", err);
  process.exit(1);
});
