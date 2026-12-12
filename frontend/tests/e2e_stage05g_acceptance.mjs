import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { performance } from "node:perf_hooks";
import { chromium } from "playwright";

const FRONTEND_URL = process.env.LUNARIS_FRONTEND_URL || "http://127.0.0.1:3000";
const SCRATCH_DIR =
  "C:\\Users\\shrih\\.gemini\\antigravity\\brain\\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\\scratch";
const SCREENSHOT_DIR = path.join(SCRATCH_DIR, "stage05g_screenshots");
const REPORT_OUT = path.join(SCRATCH_DIR, "stage05g_acceptance_metrics.json");

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    c ^= buf[i];
    for (let k = 0; k < 8; k++) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
  }
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const typeBuf = Buffer.from(type, "ascii");
  const crcBuf = Buffer.alloc(4);
  crcBuf.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 0);
  return Buffer.concat([len, typeBuf, data, crcBuf]);
}

function writeSyntheticLunarPng(filePath, size = 256) {
  const rows = [];
  for (let y = 0; y < size; y++) {
    const row = Buffer.alloc(1 + size);
    row[0] = 0; // filter none
    for (let x = 0; x < size; x++) {
      const d = Math.hypot(x - size * 0.48, y - size * 0.52);
      const val = Math.max(20, Math.min(240, Math.round(125 + 22 * Math.sin(x * 0.08) + (d < 22 ? 65 : 0))));
      row[1 + x] = val;
    }
    rows.push(row);
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 0; // grayscale
  const compressed = zlib.deflateSync(Buffer.concat(rows));
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const png = Buffer.concat([
    sig,
    pngChunk("IHDR", ihdr),
    pngChunk("IDAT", compressed),
    pngChunk("IEND", Buffer.alloc(0)),
  ]);
  fs.writeFileSync(filePath, png);
  return filePath;
}

function statsSummary(arr) {
  if (!arr.length) return { n: 0, medianMs: null, p95Ms: null, samplesMs: [] };
  const s = [...arr].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  const median = s.length % 2 === 1 ? s[mid] : Math.round((s[mid - 1] + s[mid]) / 2);
  const p95Idx = Math.min(s.length - 1, Math.ceil(s.length * 0.95) - 1);
  return { n: s.length, medianMs: median, p95Ms: s[p95Idx], samplesMs: arr };
}

async function runChromeAcceptance() {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
  });

  const consoleErrors = [];
  const simulatedOutageConsoleErrors = [];
  const failedHttp = [];
  const externalRequests = [];
  const screenshots = {};
  let simulatedOfflineOutageActive = false;

  const snap = async (page, name) => {
    const p = path.join(SCREENSHOT_DIR, `${name}.png`);
    await page.screenshot({ path: p });
    screenshots[name] = p;
  };

  const results = {
    browser: "chrome",
    workflows: {},
    checks: {},
    timings: {},
    memory: null,
    consoleErrors: [],
    failedHttpResponses: [],
    externalNetworkRequests: [],
    screenshots,
  };

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        const txt = msg.text();
        if (simulatedOfflineOutageActive && txt.includes("ERR_FAILED")) {
          simulatedOutageConsoleErrors.push(txt);
        } else {
          consoleErrors.push(txt);
        }
      }
    });
    page.on("pageerror", (err) => consoleErrors.push(`pageerror: ${err.message}`));
    page.on("response", (res) => {
      if (res.status() >= 400 && !res.url().includes("health")) {
        failedHttp.push(`${res.status()} ${res.url()}`);
      }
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

    // Clear stale localStorage before measurement
    await page.goto(FRONTEND_URL, { waitUntil: "networkidle", timeout: 30000 });
    await page.evaluate(() => localStorage.clear());

    // ---------------- WORKFLOW A: Apollo 17 Exploration + 3D Terrain ----------------
    const entrySamples = [];
    const wsSamples = [];
    const r2dSamples = [];
    const t3dSamples = [];

    for (let iter = 0; iter < 3; iter++) {
      const tE0 = performance.now();
      await page.goto(FRONTEND_URL, { waitUntil: "networkidle", timeout: 30000 });
      await page.getByText("API READY").waitFor({ timeout: 15000 });
      entrySamples.push(Math.round(performance.now() - tE0));
      if (iter === 0) await snap(page, "01_entry");

      const tW0 = performance.now();
      await page.getByRole("button", { name: /Open Apollo 17 Demonstration/i }).click();
      await page.waitForURL(/\/workspace/, { timeout: 15000 });
      await page.getByText(/Mapped Candidates \(237\/237\)/).waitFor({ timeout: 30000 });
      wsSamples.push(Math.round(performance.now() - tW0));
      if (iter === 0) {
        await page.waitForTimeout(1000);
        await snap(page, "02_workspace_main");
        await snap(page, "03_discovery_globe");
      }

      const t20 = performance.now();
      await page.keyboard.press("2");
      await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
      await page.waitForTimeout(700);
      r2dSamples.push(Math.round(performance.now() - t20));
      if (iter === 0) await snap(page, "04_regional_2d");

      const t30 = performance.now();
      await page.keyboard.press("3");
      await page.getByTestId("terrain-3d-webgl-canvas").waitFor({ timeout: 15000 });
      await page.waitForTimeout(700);
      t3dSamples.push(Math.round(performance.now() - t30));
      if (iter === 0) {
        await snap(page, "10_terrain_3d_apollo17");
        await page.getByLabel("3D terrain surface texture").selectOption("terrain_slope");
        await page.waitForTimeout(500);
        await snap(page, "11_terrain_3d_slope_overlay");
      }
    }

    results.timings.entryLoad = statsSummary(entrySamples);
    results.timings.workspaceInit = statsSummary(wsSamples);
    results.timings.regional2dSwitch = statsSummary(r2dSamples);
    results.timings.terrain3dSwitch = statsSummary(t3dSamples);
    results.checks.terrain3dWebglRendered = true;

    // Select orthomosaic_b0001 on 2D Regional Canvas + inspect boulder
    await page.keyboard.press("2");
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
    const tSel0 = performance.now();
    await page.getByRole("button", { name: "orthomosaic_b0001" }).first().click();
    await page.getByText("Unavailable (solar geometry missing)").waitFor({ timeout: 10000 });
    results.timings.boulderSelectMs = Math.round(performance.now() - tSel0);
    await snap(page, "05_boulder_inspection");

    // Hazard Controls & Cache Hit Recalculation
    await page.getByRole("button", { name: "Hazards", exact: true }).click();
    const verBefore = Number(
      ((await page.getByText(/Version h\d+/).first().textContent()) || "").match(/Version h(\d+)/)?.[1] || "1"
    );
    await page.getByLabel("Diameter Caution Cutoff (m)").fill("2.2");
    const tHaz0 = performance.now();
    await page.getByRole("button", { name: /Apply Thresholds/i }).click();
    await page.getByText(new RegExp(`Version h${verBefore + 1}`)).waitFor({ timeout: 15000 });
    results.timings.hazardRecalcMs = Math.round(performance.now() - tHaz0);
    await page.waitForTimeout(400);
    await snap(page, "06_hazard_controls");

    // Mission Compatibility Rover 0.5m
    await page.getByRole("button", { name: "Mission", exact: true }).click();
    await page.getByRole("button", { name: "Rover (0.5m)" }).click();
    await page.getByText("UNSUPPORTED", { exact: true }).waitFor({ timeout: 15000 });

    // Scientific Intelligence Dashboard (05D)
    await page.getByRole("button", { name: "Intel", exact: true }).click();
    await page.getByText("Observed Size-Frequency Distribution").waitFor({ timeout: 10000 });
    await page.waitForTimeout(250);
    await snap(page, "07_scientific_intel_dashboard");
    await page.getByText("Model Evidence & Registry").scrollIntoViewIfNeeded();
    await snap(page, "08_model_evidence_panel");
    await page.getByText("Uncertainty & Source Registry").scrollIntoViewIfNeeded();
    await snap(page, "09_uncertainty_intelligence");
    results.workflows.workflowA_apollo17Exploration = true;

    // ---------------- WORKFLOW B: New Tier B Upload + Fresh Inference ----------------
    const tierBPng = writeSyntheticLunarPng(path.join(SCRATCH_DIR, "tier_b_demo_crop.png"), 256);
    await page.getByRole("button", { name: /Upload/i }).click();
    await page.getByRole("dialog", { name: "Upload Lunar Imagery Dataset" }).waitFor({ timeout: 5000 });
    await page.locator('input[type="file"]').setInputFiles(tierBPng);
    await page.getByPlaceholder("e.g. Custom NAC Strip Crop").fill("Stage05G Tier B Crop");
    await snap(page, "12_analysis_upload_wizard");
    await page.getByRole("button", { name: /Upload & Register/i }).click();
    await page.getByText(/Image-Local Tier B Mode active/i).waitFor({ timeout: 20000 });

    await page.getByLabel("Inference profile").selectOption("quick_scan");
    await page.getByLabel("Execution mode").selectOption("essential");
    await page.getByRole("button", { name: /Run Analysis Session/i }).click();
    await page.getByRole("button", { name: "Exports", exact: true }).click();
    await page.getByText(/Background Processing & Job Stream/i).waitFor({ timeout: 10000 });
    await page.waitForTimeout(300);
    await snap(page, "13_processing_job_stream");
    await page.getByText("COMPLETED", { exact: true }).waitFor({ timeout: 90000 });
    results.workflows.workflowB_freshTierBInference = true;

    // Return to canonical Apollo 17 analysis
    await page.getByLabel("Select dataset").selectOption("apollo17");
    await page.getByRole("button", { name: "Inspect", exact: true }).click();
    await page.getByText(/Mapped Candidates \(237\/237\)/).waitFor({ timeout: 25000 });

    // ---------------- WORKFLOW C: Human Review, Polygon Editor & Baseline Restore ----------------
    await page.keyboard.press("2");
    await page.getByRole("button", { name: "orthomosaic_b0001" }).first().click();
    await page.getByRole("button", { name: "Review", exact: true }).first().click();
    await page.getByRole("button", { name: "Edit Selected Ring" }).click();
    await page.getByText(/Drag cyan\/purple vertices/i).waitFor({ timeout: 5000 });
    await snap(page, "14_polygon_editor");
    await page.getByRole("button", { name: "Cancel Draft" }).click();

    const revBeforeText = await page.getByText(/Revision Timeline \(\d+\)/).textContent();
    const revCountBefore = Number((revBeforeText || "").match(/\((\d+)\)/)?.[1] || "1");
    await page.getByRole("button", { name: "Accept", exact: true }).click();
    await page.getByText(`Revision Timeline (${revCountBefore + 1})`).waitFor({ timeout: 30000 });
    await snap(page, "15_revision_timeline");

    // Restore rev_0000_ai_baseline to append an audited clean-baseline revision!
    const revRow = page.locator("div", { hasText: "#0 • rev_0000_ai_baseline" }).filter({
      has: page.getByRole("button", { name: "Restore" }),
    }).last();
    await revRow.getByRole("button", { name: "Restore" }).click();
    await page.getByText(`Revision Timeline (${revCountBefore + 2})`).waitFor({ timeout: 30000 });
    results.workflows.workflowC_reviewAndRestore = true;

    // ---------------- WORKFLOW D: Scientific Export Bundle & ZIP Verification ----------------
    await page.getByRole("button", { name: "Exports", exact: true }).click();
    const tExp0 = performance.now();
    const exportPostPromise = page.waitForResponse(
      (res) => res.url().includes("/exports") && res.request().method() === "POST",
      { timeout: 15000 }
    );
    await page.getByRole("button", { name: /Generate Scientific Export/i }).click();
    const exportPostRes = await exportPostPromise;
    const exportAccepted = await exportPostRes.json();
    const exportJobId = exportAccepted.job_id;
    await page.getByText("GENERATE_EXPORT", { exact: true }).waitFor({ timeout: 10000 });
    // Poll actual backend job state up to 90s instead of brittle fixed 45s UI sleep
    const deadlineMs = Date.now() + 90000;
    while (Date.now() < deadlineMs) {
      const jobState = await page.evaluate(async (jid) => {
        const r = await fetch(`http://127.0.0.1:8000/v1/jobs/${jid}`);
        return r.ok ? r.json() : null;
      }, exportJobId);
      if (jobState?.status === "COMPLETED") break;
      if (jobState?.status === "FAILED" || jobState?.status === "CANCELLED") {
        throw new Error(`Export job ${exportJobId} ended unexpectedly: ${jobState.status}`);
      }
      await page.waitForTimeout(500);
    }
    await page.getByText("Phase: COMPLETED", { exact: true }).waitFor({ timeout: 20000 });
    const zipLink = page.getByRole("link", { name: /Download ZIP/i });
    await zipLink.waitFor({ timeout: 15000 });
    results.timings.exportGenerateMs = Math.round(performance.now() - tExp0);
    const zipHref = await zipLink.getAttribute("href");
    const zipCheck = await page.evaluate(async (href) => {
      const resp = await fetch(href);
      const buf = new Uint8Array(await resp.arrayBuffer());
      return { status: resp.status, size: buf.length, isPkZip: buf[0] === 0x50 && buf[1] === 0x4b };
    }, zipHref);
    results.checks.exportZipVerified = zipCheck.status === 200 && zipCheck.isPkZip && zipCheck.size > 1000;
    await snap(page, "16_scientific_export");

    // TASK 08 Verification: Confirm 3D Terrain remains enabled (execution_state preserved) and terminal job polling stops cleanly
    const terrain3dStillEnabled = await page.getByRole("button", { name: "3D Terrain" }).isEnabled();
    await page.waitForTimeout(1000);
    const postTerminalJobPolls = [];
    const pollSpy = (req) => {
      if (req.url().includes("/v1/jobs/")) {
        postTerminalJobPolls.push(req.url());
      }
    };
    page.on("request", pollSpy);
    await page.waitForTimeout(4500);
    page.off("request", pollSpy);
    results.checks.postExportTerrain3dEnabled = terrain3dStillEnabled;
    results.checks.terminalJobPollingStopped = postTerminalJobPolls.length === 0;
    results.checks.postTerminalJobPollCount = postTerminalJobPolls.length;

    results.workflows.workflowD_exportVerified =
      results.checks.exportZipVerified &&
      results.checks.postExportTerrain3dEnabled &&
      results.checks.terminalJobPollingStopped;

    // ---------------- IMMERSION FEATURES: Command Palette, Tour, Presentation, Light Theme, 1366x768 ----------------
    await page.keyboard.press("Control+k");
    await page.getByRole("dialog", { name: "LUNARIS Global Command Palette" }).waitFor({ timeout: 5000 });
    await snap(page, "17_command_palette");
    await page.keyboard.press("Escape");

    // Guided Tour step check
    await page.getByRole("button", { name: "Toggle Guided Demonstration" }).click();
    await page.getByRole("region", { name: "Guided Apollo 17 Scientific Demonstration" }).waitFor({ timeout: 5000 });
    await page.getByRole("button", { name: "Next Step" }).click();
    await page.getByText(/STEP 2 \/ 16/).waitFor({ timeout: 5000 });
    await page.getByRole("button", { name: "Exit guided demonstration" }).click();
    results.checks.guidedDemo16StepsVerified = true;

    // Presentation Mode
    await page.getByRole("button", { name: "Toggle Presentation Mode" }).click();
    await page.waitForTimeout(300);
    await snap(page, "18_presentation_mode");
    await page.getByRole("button", { name: "Toggle Presentation Mode" }).click();

    // Light Theme
    await page.getByRole("button", { name: "Toggle theme" }).click();
    await page.waitForTimeout(300);
    await snap(page, "19_light_theme");
    await page.getByRole("button", { name: "Toggle theme" }).click();

    // ---------------- WORKFLOW E: Backend Disconnect / Recovery + 1366x768 Laptop ----------------
    simulatedOfflineOutageActive = true;
    await page.route("http://127.0.0.1:8000/health", (route) => route.abort());
    await page.getByTitle(/Verify FastAPI \/ready health status/i).click();
    await page.getByText(/Local Backend Unreachable \(Preserving Cached UI State\)/i).waitFor({ timeout: 10000 });
    await page.unroute("http://127.0.0.1:8000/health");
    simulatedOfflineOutageActive = false;
    await page.getByRole("button", { name: "Retry" }).click();
    await page.getByText("API READY").waitFor({ timeout: 10000 });
    results.workflows.workflowE_connectionRecovery = true;

    // Compact laptop 1366x768 check
    await page.setViewportSize({ width: 1366, height: 768 });
    await page.keyboard.press("2");
    await page.waitForTimeout(500);
    await snap(page, "20_compact_laptop_1366x768");

    results.memory = await page.evaluate(() => {
      const m = performance.memory;
      return m
        ? {
            usedJSHeapMiB: Math.round((m.usedJSHeapSize / (1024 * 1024)) * 10) / 10,
            totalJSHeapMiB: Math.round((m.totalJSHeapSize / (1024 * 1024)) * 10) / 10,
          }
        : null;
    });
    results.consoleErrors = consoleErrors;
    results.simulatedOutageExpectedErrors = simulatedOutageConsoleErrors.length;
    results.failedHttpResponses = failedHttp;
    results.externalNetworkRequests = externalRequests;
    results.checks.zeroExternalRequestsOffline = externalRequests.length === 0;
  } finally {
    await browser.close();
  }

  return results;
}

async function runEdgeSmoke() {
  const browser = await chromium.launch({
    channel: "msedge",
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
  });
  const errors = [];
  const failed = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1366, height: 768 } });
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
    page.on("response", (r) => {
      if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`);
    });

    await page.goto(FRONTEND_URL, { waitUntil: "networkidle", timeout: 30000 });
    await page.getByText("API READY").waitFor({ timeout: 15000 });
    await page.getByRole("button", { name: /Open Apollo 17 Demonstration/i }).click();
    await page.waitForURL(/\/workspace/, { timeout: 15000 });
    await page.getByText(/Mapped Candidates \(237\/237\)/).waitFor({ timeout: 30000 });
    await page.getByRole("button", { name: "2D Regional" }).click();
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "3D Terrain" }).click();
    await page.waitForSelector(
      '[data-testid="terrain-3d-webgl-canvas"], [data-testid="terrain-3d-fallback-canvas"]',
      { timeout: 20000 }
    );
    const terrainMode = (await page.locator('[data-testid="terrain-3d-webgl-canvas"]').count()) > 0 ? "webgl" : "fallback_2d";
    await page.getByRole("button", { name: "Intel", exact: true }).click();
    await page.getByText("Observed Size-Frequency Distribution").waitFor({ timeout: 10000 });
    return { browser: "msedge", terrainMode, passed: errors.length === 0 && failed.length === 0, errors, failed };
  } finally {
    await browser.close();
  }
}

async function main() {
  const chromeRes = await runChromeAcceptance();
  const edgeRes = await runEdgeSmoke();
  const http429Count =
    chromeRes.failedHttpResponses.filter((x) => x.startsWith("429 ")).length +
    edgeRes.failed.filter((x) => x.startsWith("429 ")).length;
  const payload = { chrome: chromeRes, edge: edgeRes, http429Count, generatedUtc: new Date().toISOString() };
  fs.mkdirSync(path.dirname(REPORT_OUT), { recursive: true });
  fs.writeFileSync(REPORT_OUT, JSON.stringify(payload, null, 2), "utf-8");
  console.log(JSON.stringify(payload, null, 2));
  if (
    chromeRes.consoleErrors.length > 0 ||
    chromeRes.failedHttpResponses.length > 0 ||
    chromeRes.externalNetworkRequests.length > 0 ||
    !chromeRes.checks.terminalJobPollingStopped ||
    !chromeRes.checks.postExportTerrain3dEnabled ||
    http429Count > 0 ||
    !edgeRes.passed
  ) {
    process.exitCode = 1;
  }
}

main().catch((err) => {
  console.error("Stage 05G full acceptance failed:", err);
  process.exit(1);
});
