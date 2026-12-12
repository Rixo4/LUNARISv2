#!/usr/bin/env node
/**
 * Builds offline WebP albedo maps (2k / 4k / 8k) and a 4k tangent-space normal map
 * from NASA SVS "CGI Moon Kit" (https://svs.gsfc.nasa.gov/4720).
 *
 * Raw TIFFs are cached in frontend/public/landing/moon/raw/ (git-ignored).
 */

import fs from "node:fs";
import path from "node:path";
import { Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { fileURLToPath } from "node:url";
import sharp from "sharp";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.resolve(__dirname, "../public/landing/moon");
const RAW_DIR = path.join(OUT_DIR, "raw");
const BASE_URL = "https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720";

const SOURCES = [
  { file: "lroc_color_poles_2k.tif", out: "moon_2k.webp", quality: 82 },
  { file: "lroc_color_poles_4k.tif", out: "moon_4k.webp", quality: 82 },
  { file: "lroc_color_poles_8k.tif", out: "moon_8k.webp", quality: 82 },
];
const LDEM_FILE = "ldem_16_uint.tif";
const NORMAL_OUT = "moon_normal_4k.png";

fs.mkdirSync(RAW_DIR, { recursive: true });

async function ensureDownloaded(filename) {
  const dest = path.join(RAW_DIR, filename);
  if (fs.existsSync(dest) && fs.statSync(dest).size > 100_000) {
    console.log(`[skip] ${filename} already cached`);
    return dest;
  }
  const url = `${BASE_URL}/${filename}`;
  console.log(`[fetch] ${url}`);
  const res = await fetch(url);
  if (!res.ok || !res.body) {
    throw new Error(`Failed to download ${url}: ${res.status} ${res.statusText}`);
  }
  const tmp = `${dest}.part`;
  await pipeline(Readable.fromWeb(res.body), fs.createWriteStream(tmp));
  fs.renameSync(tmp, dest);
  const mb = (fs.statSync(dest).size / (1024 * 1024)).toFixed(1);
  console.log(`[ok] ${filename} (${mb} MB)`);
  return dest;
}

async function buildAlbedo({ file, out, quality }) {
  const src = await ensureDownloaded(file);
  const dest = path.join(OUT_DIR, out);
  await sharp(src, { limitInputPixels: false })
    .webp({ quality, effort: 5 })
    .toFile(dest);
  const kb = Math.round(fs.statSync(dest).size / 1024);
  console.log(`[built] ${out} (${kb} KB)`);
}

async function buildNormalMap() {
  const src = await ensureDownloaded(LDEM_FILE);
  const dest = path.join(OUT_DIR, NORMAL_OUT);
  const W = 4096;
  const H = 2048;

  // Read 16-bit single-channel elevation resized to 4096x2048
  const { data, info } = await sharp(src, { limitInputPixels: false })
    .toColourspace("b-w")
    .resize(W, H, { kernel: sharp.kernel.cubic })
    .raw({ depth: "ushort" })
    .toBuffer({ resolveWithObject: true });

  const elev = new Uint16Array(data.buffer, data.byteOffset, info.width * info.height);
  const rgb = Buffer.allocUnsafe(W * H * 3);

  // LDEM 16-bit values are in 0.5m units (range ~20 km across lunar surface).
  // Strength tuned for crisp grazing-angle terminator crater relief without aliasing.
  const strength = 0.0028;

  for (let y = 0; y < H; y++) {
    const yUp = y > 0 ? y - 1 : 0;
    const yDn = y < H - 1 ? y + 1 : H - 1;
    const row = y * W;
    const rowUp = yUp * W;
    const rowDn = yDn * W;

    for (let x = 0; x < W; x++) {
      const xL = x === 0 ? W - 1 : x - 1;
      const xR = x === W - 1 ? 0 : x + 1;

      const dX = (elev[row + xR] - elev[row + xL]) * strength;
      const dY = (elev[rowDn + x] - elev[rowUp + x]) * strength;

      let nx = -dX;
      let ny = dY;
      let nz = 1.0;
      const invLen = 1.0 / Math.hypot(nx, ny, nz);
      nx *= invLen;
      ny *= invLen;
      nz *= invLen;

      const idx = (row + x) * 3;
      rgb[idx] = Math.max(0, Math.min(255, Math.round((nx * 0.5 + 0.5) * 255)));
      rgb[idx + 1] = Math.max(0, Math.min(255, Math.round((ny * 0.5 + 0.5) * 255)));
      rgb[idx + 2] = Math.max(0, Math.min(255, Math.round((nz * 0.5 + 0.5) * 255)));
    }
  }

  await sharp(rgb, { raw: { width: W, height: H, channels: 3 } })
    .png({ compressionLevel: 9, palette: false })
    .toFile(dest);

  const kb = Math.round(fs.statSync(dest).size / 1024);
  console.log(`[built] ${NORMAL_OUT} (${kb} KB)`);
}

async function main() {
  for (const item of SOURCES) {
    await buildAlbedo(item);
  }
  await buildNormalMap();
  console.log("Done building Moon textures.");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
