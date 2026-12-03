#!/usr/bin/env node
// Render an exam/solution HTML file to PDF with a headless Chromium browser
// (Microsoft Edge or Google Chrome). No npm dependencies.
//
// Usage:
//   node render_pdf.mjs <input.html> <output.pdf>
//
// Environment:
//   BROWSER_PATH   full path to msedge/chrome/chromium if auto-detection fails
//   RENDER_WAIT_MS virtual time budget for KaTeX to load and render (default 15000)

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

function fail(msg) {
  console.error(`render_pdf: ${msg}`);
  process.exit(1);
}

const [input, output] = process.argv.slice(2);
if (!input || !output) {
  fail("usage: node render_pdf.mjs <input.html> <output.pdf>");
}
const inputPath = path.resolve(input);
const outputPath = path.resolve(output);
if (!fs.existsSync(inputPath)) fail(`input not found: ${inputPath}`);

function candidates() {
  const env = process.env;
  if (process.platform === "win32") {
    const roots = [env["PROGRAMFILES(X86)"], env.PROGRAMFILES, env.LOCALAPPDATA].filter(Boolean);
    const rel = [
      "Microsoft\\Edge\\Application\\msedge.exe",
      "Google\\Chrome\\Application\\chrome.exe",
      "Chromium\\Application\\chrome.exe",
    ];
    return roots.flatMap((r) => rel.map((p) => path.join(r, p)));
  }
  if (process.platform === "darwin") {
    return [
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ];
  }
  // Playwright's bundled Chromium (common on WSL/Linux dev machines), newest first.
  const pw = path.join(os.homedir(), ".cache", "ms-playwright");
  // The headless shell is preferred: full Chrome can hang when it has no display (WSL).
  const pwDirs = fs.existsSync(pw) ? fs.readdirSync(pw).sort().reverse() : [];
  const playwright = [
    ...pwDirs.filter((d) => /^chromium_headless_shell-\d+$/.test(d))
      .map((d) => path.join(pw, d, "chrome-headless-shell-linux64", "chrome-headless-shell")),
    ...pwDirs.filter((d) => /^chromium-\d+$/.test(d))
      .flatMap((d) => ["chrome-linux64", "chrome-linux"].map((sub) => path.join(pw, d, sub, "chrome"))),
  ];
  return [
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/microsoft-edge",
    "/snap/bin/chromium",
    ...playwright,
  ];
  // On WSL without a Linux browser, run this script with Windows Node instead.
}

const browser = process.env.BROWSER_PATH || candidates().find((p) => fs.existsSync(p));
if (!browser) {
  fail("no Edge/Chrome/Chromium found. Set BROWSER_PATH to the browser executable.");
}
if (!fs.existsSync(browser)) fail(`BROWSER_PATH does not exist: ${browser}`);

// Work in a local temp dir: browsers often fail to open or write UNC paths
// such as \\wsl.localhost\..., and a fresh profile avoids clashing with an
// already-running browser instance.
const work = fs.mkdtempSync(path.join(os.tmpdir(), "exam-render-"));
const tmpHtml = path.join(work, "page.html");
const tmpPdf = path.join(work, "page.pdf");
const profile = path.join(work, "profile");
fs.copyFileSync(inputPath, tmpHtml);

const wait = process.env.RENDER_WAIT_MS || "15000";
const args = [
  "--headless=new",
  "--disable-gpu",
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-extensions",
  `--user-data-dir=${profile}`,
  "--no-pdf-header-footer",
  "--run-all-compositor-stages-before-draw",
  `--virtual-time-budget=${wait}`,
  // Linux/WSL: the setuid sandbox and /dev/shm are often unavailable. The page is a local
  // file this script just wrote, so running without the sandbox is acceptable here.
  ...(process.platform === "linux" ? ["--no-sandbox", "--disable-dev-shm-usage", "--no-zygote"] : []),
  `--print-to-pdf=${tmpPdf}`,
  pathToFileURL(tmpHtml).href,
];

const res = spawnSync(browser, args, { encoding: "utf8", timeout: 90000 });
if (res.error) fail(`could not run browser: ${res.error.message}`);

let ok = false;
if (fs.existsSync(tmpPdf) && fs.statSync(tmpPdf).size > 0) {
  const head = Buffer.alloc(4);
  const fd = fs.openSync(tmpPdf, "r");
  fs.readSync(fd, head, 0, 4, 0);
  fs.closeSync(fd);
  ok = head.toString("latin1") === "%PDF";
}
if (!ok) {
  const detail = (res.stderr || "").split(/\r?\n/).filter(Boolean).slice(-5).join("\n");
  fail(`browser did not produce a valid PDF (exit ${res.status}).\n${detail}`);
}

fs.mkdirSync(path.dirname(outputPath), { recursive: true });
fs.copyFileSync(tmpPdf, outputPath);
try {
  fs.rmSync(work, { recursive: true, force: true });
} catch {
  // the browser may still hold the profile for a moment; leaving temp files is harmless
}

const html = fs.readFileSync(inputPath, "utf8");
if (html.includes("cdn.jsdelivr.net/npm/katex")) {
  console.log("render_pdf: note: KaTeX loads from the CDN; without internet, formulas stay as raw $...$. Check the PDF.");
}
console.log(`render_pdf: wrote ${outputPath} (${fs.statSync(outputPath).size} bytes) using ${path.basename(browser)}`);
