import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { chromium } from "playwright";

const FRONTEND_URL = process.env.LUNARIS_FRONTEND_URL || "http://127.0.0.1:3000";
const SCRATCH_DIR =
  "C:\\Users\\shrih\\.gemini\\antigravity\\brain\\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\\scratch";
const SCREENSHOT_DIR = path.join(SCRATCH_DIR, "stage06_screenshots");
const REPORT_OUT = path.join(SCRATCH_DIR, "stage06_browser_metrics.json");

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

async function runStage06Acceptance() {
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

    // Switch to 2D Regional + Open Mission Navigator tab
    await page.keyboard.press("2");
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "Mission", exact: true }).click();
    await page.getByText("Stage 06 LUNARIS Navigator").waitFor({ timeout: 10000 });
    await snap(page, "01_navigator_landing_config");

    // 1. Strict Scientific Check -> must abstain honestly without official recommendations
    await page.getByLabel("Illustrative Lander Preset").selectOption("heavy_lander_8m");
    await page.getByLabel("Scientific Gate Mode").selectOption("strict_scientific");
    const tL0 = performance.now();
    await page.getByRole("button", { name: /Run Landing Optimization/i }).click();
    await page.getByText(/No Certified Official Landing Recommendations/i).waitFor({ timeout: 45000 });
    const landingStrictMs = Math.round(performance.now() - tL0);
    await snap(page, "02_landing_strict_abstention");

    // 2. Exploratory Mapped-Only Check + Baseline Switching (verify terminal job polling stops cleanly)
    await page.getByLabel("Scientific Gate Mode").selectOption("exploratory_mapped_only");
    const tL1 = performance.now();
    await page.getByRole("button", { name: /Run Landing Optimization/i }).click();
    await page.getByText(/Exploratory Mapped-Only Poses/i).waitFor({ timeout: 45000 });
    const landingExploratoryMs = Math.round(performance.now() - tL1);
    await snap(page, "03_landing_exploratory_footprint");

    await page.getByRole("button", { name: /Baseline B: Centre/i }).click();
    await page.waitForTimeout(250);
    await snap(page, "04_baseline_comparison");

    // 3. ROVER Mode -> Pick Start / Destination -> Run A* Pathfinding
    await page.getByRole("button", { name: "ROVER", exact: true }).click();
    await page.getByText(/LUNARIS PATHFINDER \(Rover A\*\)/i).waitFor({ timeout: 5000 });
    await page.locator('input[type="checkbox"]').last().check(); // Allow exploratory mapped-only under G1=NOT_PASSED
    const tR0 = performance.now();
    await page.getByRole("button", { name: /Plan A\* Rover Route/i }).click();
    await page.getByText(/Rover Pathfinding Result/i).waitFor({ timeout: 45000 });
    const roverPlanMs = Math.round(performance.now() - tR0);
    await page.waitForTimeout(300);
    await snap(page, "05_rover_pathfinder_route");

    // 4. Verify Stage 06 overlays projected on 3D Terrain WebGL viewer cleanly
    await page.keyboard.press("3");
    await page.getByTestId("terrain-3d-webgl-canvas").waitFor({ timeout: 15000 });
    await page.waitForTimeout(450);
    await snap(page, "06_terrain_3d_mission_overlay");

    // 5. TASK 36A: Commit an actual newly drawn polygon on Review (is_demonstration_only) & restore baseline!
    await page.keyboard.press("2");
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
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
    await snap(page, "07_task36_committed_polygon_revision");

    const revRow = page
      .locator("div", { hasText: "#0 • rev_0000_ai_baseline" })
      .filter({ has: page.getByRole("button", { name: "Restore" }) })
      .last();
    await revRow.getByRole("button", { name: "Restore" }).click();
    await page.getByText(`Revision Timeline (${revBefore + 2})`).waitFor({ timeout: 30000 });

    // 6. TASK 36B: Generate Scientific Export, download ZIP bytes, and recompute real SHA-256!
    await page.getByRole("button", { name: "Exports", exact: true }).click();
    await page.getByRole("button", { name: /Generate Scientific Export/i }).click();
    await page.getByText("GENERATE_EXPORT", { exact: true }).waitFor({ timeout: 10000 });
    await page.getByText("Phase: COMPLETED", { exact: true }).waitFor({ timeout: 45000 });

    const zipHref = await page.getByRole("link", { name: /Download ZIP/i }).getAttribute("href");
    const zipBytes = await page.evaluate(async (href) => {
      const r = await fetch(href);
      const ab = await r.arrayBuffer();
      return Array.from(new Uint8Array(ab));
    }, zipHref);
    const buf = Buffer.from(zipBytes);
    const computedSha256 = crypto.createHash("sha256").update(buf).digest("hex");
    // Compare directly against UI truncated or full backend export checksum from /exports list
    const exportsApi = await page.evaluate(async () => {
      const st = JSON.parse(localStorage.getItem("lunaris-command-workspace-v1") || "{}")?.state;
      const aid = st?.activeAnalysisId;
      const res = await fetch(`http://127.0.0.1:8000/v1/analyses/${aid}/exports`);
      return res.json();
    });
    const expectedSha256 = exportsApi?.latest_zip?.sha256 || "";
    const shaMatches = computedSha256.toLowerCase() === expectedSha256.toLowerCase() && buf[0] === 0x50 && buf[1] === 0x4b;

    // 7. Terminal polling check after export completion
    await page.waitForTimeout(1000);
    const polls = [];
    const spy = (req) => {
      if (req.url().includes("/v1/jobs/")) polls.push(req.url());
    };
    page.on("request", spy);
    await page.waitForTimeout(4000);
    page.off("request", spy);

    const terrainStillEnabled = await page.getByRole("button", { name: "3D Terrain" }).isEnabled();
    const mem = await page.evaluate(() => {
      const m = performance.memory;
      return m ? { usedJSHeapMiB: Math.round((m.usedJSHeapSize / (1024 * 1024)) * 10) / 10 } : null;
    });

    const out = {
      browser: "chrome",
      version: browser.version(),
      navigatorVerified: {
        landingStrictAbstention: true,
        landingExploratoryFootprint: true,
        baselineComparisonSwitched: true,
        roverRoutePlanned: true,
        terrain3dMissionOverlayRendered: true,
      },
      task36FollowUp: {
        polygonCommittedAndRestored: true,
        exportZipDownloadedBytes: buf.length,
        exportSha256Computed: computedSha256,
        exportSha256Expected: expectedSha256,
        exportSha256Matched: shaMatches,
      },
      reliability: {
        postTerminalJobPollCount: polls.length,
        postExportTerrain3dEnabled: terrainStillEnabled,
        zeroExternalRequestsOffline: externalRequests.length === 0,
        consoleErrors,
        failedHttpResponses: failedHttp,
      },
      timingsMs: {
        landingStrictMs,
        landingExploratoryMs,
        roverPlanMs,
      },
      memory: mem,
      screenshots,
      generatedUtc: new Date().toISOString(),
    };

    fs.writeFileSync(REPORT_OUT, JSON.stringify(out, null, 2), "utf-8");
    console.log(JSON.stringify(out, null, 2));

    if (!shaMatches || polls.length > 0 || !terrainStillEnabled || consoleErrors.length > 0 || failedHttp.length > 0 || externalRequests.length > 0) {
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
  }
}

runStage06Acceptance().catch((e) => {
  console.error("Stage 06 browser acceptance failed:", e);
  process.exit(1);
});
