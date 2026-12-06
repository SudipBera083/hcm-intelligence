import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import zlib from "node:zlib";
import { expect, test, type Page } from "@playwright/test";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SCREENSHOTS_DIR = path.resolve(__dirname, "../../docs/screenshots");
const PERF_OUTPUT_PATH = path.resolve(__dirname, "../test-results/e2e-perf.json");

const DEMO_USERNAME = process.env.E2E_DEMO_USERNAME || "demo_northstar_global_enterpr";
const DEMO_PASSWORD = process.env.E2E_DEMO_PASSWORD || "";

const perfMetrics: Record<string, number> = {};

function ensureDir(dir: string) {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

function decodeAscii85(input: string): Buffer {
  const cleaned = input.replace(/\s+/g, "").replace(/~>$/, "");
  const out: number[] = [];
  let i = 0;
  while (i < cleaned.length) {
    if (cleaned[i] === "z") {
      out.push(0, 0, 0, 0);
      i += 1;
      continue;
    }
    const chunk = cleaned.slice(i, i + 5);
    const padLen = 5 - chunk.length;
    const padded = chunk + "u".repeat(padLen);
    let val = 0;
    for (let j = 0; j < 5; j++) {
      val = val * 85 + (padded.charCodeAt(j) - 33);
    }
    const bytes = [
      (val >>> 24) & 0xff,
      (val >>> 16) & 0xff,
      (val >>> 8) & 0xff,
      val & 0xff,
    ];
    out.push(...bytes.slice(0, 4 - padLen));
    i += chunk.length;
  }
  return Buffer.from(out);
}

async function loginThroughUI(page: Page): Promise<number> {
  if (!DEMO_PASSWORD) {
    throw new Error("E2E_DEMO_PASSWORD environment variable must be set.");
  }
  await page.goto("/login");
  await page.getByPlaceholder("demo").fill(DEMO_USERNAME);
  await page.getByPlaceholder("••••••••").fill(DEMO_PASSWORD);
  const t0 = performance.now();
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(
    page.getByRole("heading", { name: "Northstar Global Enterprises" })
  ).toBeVisible();
  return Math.round(performance.now() - t0);
}

test.describe.serial("HCM Intelligence Enterprise E2E", () => {
  test.beforeAll(() => {
    ensureDir(SCREENSHOTS_DIR);
    ensureDir(path.dirname(PERF_OUTPUT_PATH));
  });

  test.afterAll(() => {
    fs.writeFileSync(PERF_OUTPUT_PATH, JSON.stringify(perfMetrics, null, 2), "utf-8");
  });

  test("1. Authentication & unauthenticated route protection", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/demo");
    await expect(page).toHaveURL(/\/login/);

    perfMetrics.login_ms = await loginThroughUI(page);
  });

  test("2. Executive Dashboard renders persisted Northstar data", async ({ page }) => {
    await loginThroughUI(page);
    const t0 = performance.now();
    await expect(
      page.getByText("SYNTHETIC ENTERPRISE DEMO", { exact: true })
    ).toBeVisible();
    await expect(page.getByText("Employees Monitored")).toBeVisible();
    await expect(page.getByText("Completeness").first()).toBeVisible();
    await expect(page.getByText("Evidence-Based AI Investigation Preview")).toBeVisible();
    perfMetrics.dashboard_render_ms = Math.round(performance.now() - t0);

    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "executive-dashboard.png"),
      fullPage: true,
    });

    await page.getByRole("link", { name: /Demo Center/i }).click();
    await expect(page).toHaveURL(/\/demo/);
  });

  test("3. Demo Center loads 6 stages, safety indicators, and pagination", async ({
    page,
  }) => {
    await loginThroughUI(page);
    const t0 = performance.now();
    await page.goto("/demo");
    await expect(
      page.getByRole("heading", { name: "Northstar Global Enterprises" })
    ).toBeVisible();
    await expect(page.getByText("Synthetic / Mock Mode")).toBeVisible();
    await expect(page.getByText("Deterministic AI Fallback")).toBeVisible();
    await expect(page.getByText("1. Data Sources")).toBeVisible();
    await expect(page.getByText("2. Synchronization")).toBeVisible();
    await expect(page.getByText("3. Validation")).toBeVisible();
    await expect(page.getByText("4. Reconciliation")).toBeVisible();
    await expect(page.getByText("5. Investigation")).toBeVisible();
    await expect(page.getByText("6. Reporting")).toBeVisible();
    await expect(page.getByText(/Total field-level findings:/i)).toBeVisible();
    perfMetrics.demo_center_load_ms = Math.round(performance.now() - t0);

    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-center.png"),
      fullPage: true,
    });
  });

  test("4. Synchronization executes via synthetic/mock connector", async ({ page }) => {
    await loginThroughUI(page);
    await page.goto("/demo");
    await expect(page.getByText("Northstar Oracle Fusion HCM").first()).toBeVisible();

    await page.getByRole("button", { name: "Sync Now" }).first().click();
    await expect(page.getByRole("dialog")).toBeVisible();

    const syncRespPromise = page.waitForResponse(
      (res) => res.url().includes("/sync-async/") && res.request().method() === "POST"
    );
    await page.getByRole("button", { name: "Start Synchronization" }).click();
    const syncResp = await syncRespPromise;
    expect([202, 409]).toContain(syncResp.status());
    await expect(page.getByText(/Last Sync: SUCCESS/i).first()).toBeVisible();
  });

  test("5. Validation scan executes VAL-001..VAL-018 and displays results", async ({
    page,
  }) => {
    await loginThroughUI(page);
    await page.goto("/demo");

    await page.getByRole("button", { name: "Run Validation Scan" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();

    const t0 = performance.now();
    const valRespPromise = page.waitForResponse(
      (res) =>
        res.url().includes("/validation-rules/run-scan/") &&
        res.request().method() === "POST"
    );
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Run Validation Scan" })
      .click();
    const valResp = await valRespPromise;
    expect(valResp.status()).toBe(200);
    perfMetrics.validation_scan_ms = Math.round(performance.now() - t0);

    await page.goto("/validation");
    await expect(page.getByRole("heading", { name: "Data Validation" })).toBeVisible();
    await expect(page.locator("table tbody tr").first()).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "validation-results.png"),
      fullPage: true,
    });
  });

  test("6. Reconciliation executes, filters salary & missing employees, and paginates", async ({
    page,
  }) => {
    await loginThroughUI(page);
    await page.goto("/demo");

    await page.getByRole("button", { name: "Execute Reconciliation" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();

    const t0 = performance.now();
    const recRespPromise = page.waitForResponse(
      (res) =>
        res.url().includes("/reconciliation-jobs/run/") &&
        res.request().method() === "POST"
    );
    await page.getByRole("button", { name: "Run Reconciliation" }).click();
    const recResp = await recRespPromise;
    expect(recResp.status()).toBe(201);
    perfMetrics.reconciliation_ms = Math.round(performance.now() - t0);

    // Filter salary mismatch
    await page
      .getByLabel("Filter by discrepancy category")
      .selectOption("SALARY_MISMATCH");
    await expect(page.getByText("SALARY_MISMATCH").first()).toBeVisible();

    // Filter missing employee
    await page
      .getByLabel("Filter by discrepancy category")
      .selectOption("MISSING_IN_SOURCE_B");
    await expect(page.getByText("MISSING_IN_SOURCE_B").first()).toBeVisible();

    // Reset filter and test pagination
    await page.getByLabel("Filter by discrepancy category").selectOption("");
    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByText(/Page 2/i)).toBeVisible();

    await page.goto("/reconciliation");
    await expect(page.getByRole("heading", { name: "Reconciliation" })).toBeVisible();
    await expect(page.locator("table tbody tr").first()).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "reconciliation-results.png"),
      fullPage: true,
    });
  });

  test("7. AI Investigation launches from persisted evidence with deterministic fallback", async ({
    page,
  }) => {
    await loginThroughUI(page);
    await page.goto("/demo");

    const invBtn = page.getByRole("button", { name: /^Investigate / }).first();
    await expect(invBtn).toBeVisible();

    const t0 = performance.now();
    const invRespPromise = page.waitForResponse(
      (res) =>
        res.url().includes("/investigations/") && res.request().method() === "POST"
    );
    await invBtn.click();
    const invResp = await invRespPromise;
    expect(invResp.status()).toBe(201);
    perfMetrics.investigation_ms = Math.round(performance.now() - t0);

    await expect(
      page.getByText("Deterministic Fallback (No Live LLM)").first()
    ).toBeVisible();

    await page.goto("/investigations");
    await expect(page.getByRole("heading", { name: "AI Investigation" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "ai-investigation.png"),
      fullPage: true,
    });
  });

  test("8. Executive PDF downloads and is a valid non-empty PDF", async ({ page }) => {
    await loginThroughUI(page);
    await page.goto("/demo");

    const t0 = performance.now();
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Generate & Download Executive PDF" }).click();
    const download = await downloadPromise;
    perfMetrics.pdf_download_ms = Math.round(performance.now() - t0);

    expect(download.suggestedFilename()).toBe("executive-quality_report.pdf");
    const savedPath = path.join(
      path.dirname(PERF_OUTPUT_PATH),
      "executive-quality_report.pdf"
    );
    await download.saveAs(savedPath);

    const bytes = fs.readFileSync(savedPath);
    expect(bytes.length).toBeGreaterThan(500);
    expect(bytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");

    // Extract ASCII85 + FlateDecode PDF streams and verify persisted content & zero secret leakage
    const rawStr = bytes.toString("latin1");
    const streamRegex = /stream\r?\n([\s\S]*?)endstream/g;
    const textParts: string[] = [];
    let match: RegExpExecArray | null;
    while ((match = streamRegex.exec(rawStr)) !== null) {
      let buf = Buffer.from(match[1].trim(), "latin1");
      if (match[1].trim().endsWith("~>")) {
        buf = decodeAscii85(match[1].trim());
      }
      let decoded = buf.toString("latin1");
      try {
        decoded = zlib.inflateSync(buf).toString("latin1");
      } catch {
        // Keep uncompressed stream as-is
      }
      const litMatches = decoded.match(/\(([^()]*)\)/g) || [];
      textParts.push(...litMatches.map((s) => s.slice(1, -1)));
    }
    const pdfText = textParts.join(" ");
    expect(pdfText).toContain("Northstar Global Enterprises");
    expect(pdfText).toContain("Executive Data Quality Report");
    expect(pdfText).toContain("Overall Quality Score");
    expect(pdfText).toContain("Cross-System Reconciliation Summary");
    expect(pdfText).toContain("Top Critical");
    expect(pdfText).toContain("Recent AI Investigations");
    expect(pdfText).toContain("Synthetic Data Disclaimer");
    expect(pdfText).not.toContain(DEMO_PASSWORD);
  });

  test("9. Session refresh restores workflow state and logout blocks protected routes", async ({
    page,
  }) => {
    await loginThroughUI(page);
    await page.goto("/demo");
    await expect(
      page.getByRole("heading", { name: "Northstar Global Enterprises" })
    ).toBeVisible();

    await page.reload();
    await expect(page).toHaveURL(/\/demo/);
    await expect(
      page.getByRole("heading", { name: "Northstar Global Enterprises" })
    ).toBeVisible();

    await page.getByRole("button", { name: /Sign out/i }).click();
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/demo");
    await expect(page).toHaveURL(/\/login/);
  });
});
