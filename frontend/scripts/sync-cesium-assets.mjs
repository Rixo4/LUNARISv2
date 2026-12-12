import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const cesiumBuild = path.join(frontendRoot, "node_modules", "cesium", "Build", "Cesium");
const targetDir = path.join(frontendRoot, "public", "cesium");

if (!fs.existsSync(cesiumBuild)) {
  console.error("Cesium build folder not found at:", cesiumBuild);
  process.exit(1);
}

const subdirs = ["Workers", "Assets", "Widgets", "ThirdParty"];
fs.mkdirSync(targetDir, { recursive: true });
for (const sub of subdirs) {
  const src = path.join(cesiumBuild, sub);
  const dst = path.join(targetDir, sub);
  if (fs.existsSync(src)) {
    fs.cpSync(src, dst, { recursive: true, force: true });
  }
}
const cesiumJsSrc = path.join(cesiumBuild, "Cesium.js");
const cesiumJsDst = path.join(targetDir, "Cesium.js");
if (fs.existsSync(cesiumJsSrc)) {
  fs.cpSync(cesiumJsSrc, cesiumJsDst, { force: true });
}
const cssSrc = path.join(cesiumBuild, "Widgets", "widgets.css");
if (fs.existsSync(cssSrc)) {
  fs.mkdirSync(path.join(targetDir, "Widgets"), { recursive: true });
  fs.copyFileSync(cssSrc, path.join(targetDir, "Widgets", "widgets.css"));
}
console.log("Synced local offline Cesium assets ->", targetDir);
