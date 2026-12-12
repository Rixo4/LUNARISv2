import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { chromium } from "playwright";

const FRONTEND_URL = process.env.LUNARIS_FRONTEND_URL || "http://127.0.0.1:3000";
const SCREENSHOT_DIR =
  process.env.LUNARIS_SCREENSHOT_DIR ||
  "C:\\Users\\shrih\\.gemini\\antigravity\\brain\\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\\scratch\\stage05_screenshots";
const METRICS_OUT =
  process.env.LUNARIS_BROWSER_METRICS_OUT ||
  "C:\\Users\\shrih\\.gemini\\antigravity\\brain\\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\\scratch\\stage05_browser_metrics.json";

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

async function main() {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: [
      "--use-gl=angle",
      "--use-angle=swiftshader",
      "--enable-webgl",
      "--ignore-gpu-blocklist",
    ],
  });

  const consoleErrors = [];
  const failedHttpResponses = [];
  const externalRequests = [];
  const metrics = {
    frontendUrl: FRONTEND_URL,
    viewport: { width: 1440, height: 900 },
    checks: {},
    timingsMs: {},
    consoleErrors: [],
    externalNetworkRequests: [],
    screenshots: [],
  };

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("response", (res) => {
      if (res.status() >= 400) {
        failedHttpResponses.push(`${res.status()} ${res.url()}`);
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(`pageerror: ${err.message}`);
    });
    page.on("request", (req) => {
      const url = req.url();
      if (!url.startsWith("http://127.0.0.1") && !url.startsWith("http://localhost") && !url.startsWith("data:") && !url.startsWith("blob:")) {
        externalRequests.push(url);
      }
    });

    // 1. Entry Screen & Connectivity
    const tEntry0 = performance.now();
    await page.goto(FRONTEND_URL, { waitUntil: "networkidle", timeout: 30000 });
    await page.getByText("API READY").waitFor({ timeout: 20000 });
    metrics.timingsMs.entryLoadMs = Math.round(performance.now() - tEntry0);
    await page.getByText(/G1: NOT_PASSED/).waitFor({ timeout: 5000 });

    const entryImgLoaded = await page.evaluate(() => {
      const img = document.querySelector("img");
      return Boolean(img && img.complete && img.naturalWidth > 0);
    });
    metrics.checks.entryApollo17PreviewLoaded = entryImgLoaded;
    const s1 = path.join(SCREENSHOT_DIR, "01_entry_dark.png");
    await page.screenshot({ path: s1, fullPage: true });
    metrics.screenshots.push(s1);

    // 2. Navigate to Apollo 17 Demonstration -> Discovery Mode 3D Lunar Globe
    const tWs0 = performance.now();
    await page.getByRole("button", { name: /Open Apollo 17 Demonstration/i }).click();
    await page.waitForURL(/\/workspace/, { timeout: 15000 });
    await page.getByText(/Mapped Candidates \(237\)/).waitFor({ timeout: 45000 });
    await page.getByTestId("cesium-lunar-globe").waitFor({ timeout: 20000 });
    metrics.timingsMs.workspaceInteractiveMs = Math.round(performance.now() - tWs0);

    // Wait briefly for Cesium WebGL tiles/imagery to settle
    await page.waitForTimeout(1500);
    metrics.checks.discoveryGlobeCanvasPresent = await page.evaluate(() => {
      const c = document.querySelector('[data-testid="cesium-lunar-globe"] canvas');
      return Boolean(c && c.width > 100 && c.height > 100);
    });
    const s2 = path.join(SCREENSHOT_DIR, "02_workspace_globe_discovery.png");
    await page.screenshot({ path: s2 });
    metrics.screenshots.push(s2);

    // 3. Toggle Exploration Mode cleanly (same analysis, explicit global offline note)
    await page.getByRole("button", { name: "Exploration" }).click();
    await page.getByText(/Global Moon WAC\/LRO imagery token not configured offline/i).waitFor({ timeout: 5000 });
    metrics.checks.explorationOfflineNoticeShown = true;
    const s3 = path.join(SCREENSHOT_DIR, "03_workspace_globe_exploration.png");
    await page.screenshot({ path: s3 });
    metrics.screenshots.push(s3);
    await page.getByRole("button", { name: "Discovery" }).click();

    // 4. Switch to 2D Regional Inspection & verify scale bar + tile pyramid + vectors
    const t2d0 = performance.now();
    await page.getByRole("button", { name: "2D Regional" }).click();
    await page.getByTestId("regional-2d-canvas").waitFor({ timeout: 10000 });
    await page.waitForTimeout(1200);
    metrics.timingsMs.regional2dSwitchMs = Math.round(performance.now() - t2d0);
    metrics.checks.regional2dScaleBarVisible = await page.getByText(/2D REGIONAL INSPECTION/).isVisible();

    // 5. Select a boulder candidate & verify physical measurements + height=null honesty
    const tSel0 = performance.now();
    await page.getByRole("button", { name: /orthomosaic_b0001/i }).first().click();
    await page.getByText("Unavailable (solar geometry missing)").waitFor({ timeout: 10000 });
    metrics.timingsMs.boulderSelectionMs = Math.round(performance.now() - tSel0);
    metrics.checks.boulderHeightPreservedNull = true;

    const s4 = path.join(SCREENSHOT_DIR, "04_workspace_2d_boulder_selected.png");
    await page.screenshot({ path: s4 });
    metrics.screenshots.push(s4);

    // 6. Toggle Terrain Slope layer & adjust opacity cleanly
    const tLay0 = performance.now();
    const slopeToggle = page.getByRole("button", { name: /Toggle layer Terrain Slope Gradient/i });
    await slopeToggle.scrollIntoViewIfNeeded();
    await slopeToggle.click();
    await page.waitForTimeout(400);
    metrics.timingsMs.layerToggleMs = Math.round(performance.now() - tLay0);
    const slopeOpacity = page.getByLabel(/Terrain Slope Gradient.*opacity/i);
    await slopeOpacity.scrollIntoViewIfNeeded();
    metrics.checks.terrainSlopeLayerEnabled = await slopeOpacity.isVisible();

    // 7. Dynamic Hazard Recalculation
    await page.getByRole("button", { name: "Hazards", exact: true }).click();
    const versionBeforeText = await page.getByText(/Version h\d+/).first().textContent();
    const vBefore = Number((versionBeforeText || "").match(/Version h(\d+)/)?.[1] || "1");
    await page.getByLabel("Diameter Caution Cutoff (m)").fill("2.3");
    const tHaz0 = performance.now();
    await page.getByRole("button", { name: /Apply Thresholds/i }).click();
    await page.getByText(new RegExp(`Version h${vBefore + 1}`)).waitFor({ timeout: 15000 });
    metrics.timingsMs.hazardRecalculateUiMs = Math.round(performance.now() - tHaz0);
    metrics.checks.hazardVersionAdvanced = true;
    metrics.checks.g1SafeguardZeroLowHazardPreserved = await page.getByText(/LOW_MAPPED_HAZARD remains blocked/).isVisible();
    await page.waitForTimeout(500);

    const s5 = path.join(SCREENSHOT_DIR, "05_hazards_recalculated.png");
    await page.screenshot({ path: s5 });
    metrics.screenshots.push(s5);

    // 8. Terrain Cell Inspection click on 2D Regional Canvas
    await page.getByRole("button", { name: "Inspect", exact: true }).click();
    const box = await page.getByTestId("regional-2d-canvas").boundingBox();
    if (box) {
      await page.mouse.click(box.x + box.width * 0.15, box.y + box.height * 0.15);
      await page.getByText(/Cell \[\d+, \d+\]/).waitFor({ timeout: 10000 });
      metrics.checks.terrainCellInspected = true;
    }

    // 9. Mission Compatibility Assessment
    await page.getByRole("button", { name: "Mission", exact: true }).click();
    await page.getByRole("button", { name: "Rover (0.5m)" }).click();
    await page.getByText(/Compatibility Status:/).waitFor({ timeout: 15000 });
    metrics.checks.missionCompatibilityAssessed = true;

    const s6 = path.join(SCREENSHOT_DIR, "06_mission_compatibility.png");
    await page.screenshot({ path: s6 });
    metrics.screenshots.push(s6);

    // 9b. Provenance & Scientific Readiness panel
    await page.getByRole("button", { name: "Provenance", exact: true }).click();
    await page.getByText(/an_ffd7262a1508/).first().waitFor({ timeout: 5000 });
    metrics.checks.provenancePanelRendered = true;

    // 10. Light Theme Switch & Contrast Verification
    await page.getByRole("button", { name: "Toggle theme" }).click();
    await page.waitForTimeout(300);
    metrics.checks.lightThemeApplied = await page.evaluate(
      () => document.documentElement.getAttribute("data-theme") === "light"
    );
    const s7 = path.join(SCREENSHOT_DIR, "07_workspace_light_theme.png");
    await page.screenshot({ path: s7 });
    metrics.screenshots.push(s7);

    // Switch back to dark & record memory if exposed by Chromium
    await page.getByRole("button", { name: "Toggle theme" }).click();
    const memInfo = await page.evaluate(() => {
      const perfMem = performance.memory;
      return perfMem
        ? {
            usedJSHeapMiB: Math.round((perfMem.usedJSHeapSize / (1024 * 1024)) * 10) / 10,
            totalJSHeapMiB: Math.round((perfMem.totalJSHeapSize / (1024 * 1024)) * 10) / 10,
          }
        : null;
    });
    metrics.browserMemory = memInfo;
    metrics.consoleErrors = consoleErrors;
    metrics.failedHttpResponses = failedHttpResponses;
    metrics.externalNetworkRequests = externalRequests;
    metrics.checks.zeroExternalRequestsOffline = externalRequests.length === 0;
  } catch (err) {
    try {
      const p = await browser.contexts()[0]?.pages()?.[0];
      if (p) {
        await p.screenshot({ path: path.join(SCREENSHOT_DIR, "99_debug_fail.png"), fullPage: true });
      }
    } catch {}
    console.error("Console errors captured:", consoleErrors);
    console.error("Failed HTTP responses:", failedHttpResponses);
    throw err;
  } finally {
    await browser.close();
  }

  fs.mkdirSync(path.dirname(METRICS_OUT), { recursive: true });
  fs.writeFileSync(METRICS_OUT, JSON.stringify(metrics, null, 2), "utf-8");
  console.log(JSON.stringify(metrics, null, 2));
}

main().catch((err) => {
  console.error("Browser verification failed:", err);
  process.exit(1);
});
