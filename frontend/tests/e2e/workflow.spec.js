import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const credentials = {
  name: "Phase Four Tester",
  organization: "Phase Four Test Workspace",
  email: "phase-four-workflow@example.com",
  password: "controlled-test-password-2026",
};

function sampleCsv() {
  const rows = [
    "device_id,timestamp,energy_kwh,measurement_type,department,application_name",
  ];
  for (let index = 0; index < 21; index += 1) {
    const minutes = index * 15;
    const hour = String(Math.floor(minutes / 60)).padStart(2, "0");
    const minute = String(minutes % 60).padStart(2, "0");
    const energy = index === 20 ? 20 : 1;
    rows.push(
      `csv-device,2026-06-01T${hour}:${minute}:00Z,${energy},measured_whole_device,Engineering,batch-worker`,
    );
  }
  rows.push("invalid-device,not-a-time,2,measured_whole_device,Engineering,batch-worker");
  return Buffer.from(`${rows.join("\n")}\n`);
}

async function uploadAndConfirm(page, { name, mimeType, buffer, expectedRows, invalidRows = 0 }) {
  await page.goto("/data-import");
  await page.getByLabel("Choose a CSV, XLSX, or XLS file").setInputFiles({
    name,
    mimeType,
    buffer,
  });
  await page.getByRole("button", { name: "Upload and preview" }).click();
  await expect(page.getByRole("heading", { name: "Preview your records" })).toBeVisible();
  await expect(page.getByText(`${expectedRows + invalidRows} data rows`, { exact: false })).toBeVisible();
  await page.getByText("Review detected field matching").click();
  await expect(page.getByLabel("Date and time")).toHaveValue("timestamp");
  await expect(page.getByLabel("Energy (kWh)")).toHaveValue("energy_kwh");

  await page.getByRole("button", { name: "Validate records" }).click();
  await expect(page.getByRole("heading", { name: "Review before importing" })).toBeVisible();
  await expect(page.getByText("Valid unique rows")).toBeVisible();
  if (invalidRows > 0) {
    await expect(page.getByText(`${invalidRows} row(s) need attention`, { exact: false })).toBeVisible();
    await page.getByLabel("Import only valid rows and skip rows with errors.").check();
  }
  await page.getByLabel("I reviewed the summary and confirm this import.").check();
  await page.getByRole("button", { name: new RegExp(`Import ${expectedRows} valid row`) }).click();
  await expect(page.getByRole("heading", { name: "Analysis ready" })).toBeVisible();
  await expect(page.getByText(`${expectedRows} records imported`, { exact: true })).toBeVisible();
}

test("user can register, import CSV/XLSX, review analytics, and download a report", async ({ page, request }) => {
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));

  await page.goto("/register");
  await page.getByLabel("Full name").fill(credentials.name);
  await page.getByLabel("Organization").fill(credentials.organization);
  await page.getByLabel("Work email").fill(credentials.email);
  await page.getByLabel("Password").fill(credentials.password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: /Start with your organization/ })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: /Start with your organization/ })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email address").fill(credentials.email);
  await page.getByLabel("Password").fill("incorrect-test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Invalid email or password");
  await page.getByLabel("Password").fill(credentials.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  const token = await page.evaluate(() => localStorage.getItem("carbontrace_token"));
  expect(token).toBeTruthy();
  const headers = { Authorization: `Bearer ${token}` };
  const factorResponse = await request.post("/api/analytics/emission-factors", {
    headers,
    data: {
      region: "QA-REGION",
      grams_co2e_per_kwh: 675,
      source: "Phase 4 controlled test factor",
      effective_from: "2020-01-01T00:00:00Z",
      methodology: "Controlled test factor only",
    },
  });
  expect(factorResponse.status()).toBe(200);

  const csv = sampleCsv();
  await uploadAndConfirm(page, {
    name: "phase4-energy.csv",
    mimeType: "text/csv",
    buffer: csv,
    expectedRows: 21,
    invalidRows: 1,
  });

  const workbook = await readFile(resolve("tests/e2e/fixtures/phase4-energy.xlsx"));
  await uploadAndConfirm(page, {
    name: "phase4-energy.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: workbook,
    expectedRows: 2,
  });

  const energyResponse = await request.get("/api/analytics/energy", { headers });
  expect(energyResponse.status()).toBe(200);
  const energy = await energyResponse.json();
  expect(energy.measured_whole_device_kwh).toBe(42.5);
  expect(energy.estimated_whole_device_kwh).toBe(1.5);
  expect(energy.whole_device_energy_kwh).toBe(44);
  expect(energy.record_count).toBe(23);

  const dashboardResponse = await request.get("/api/dashboard", { headers });
  expect(dashboardResponse.status()).toBe(200);
  const dashboard = await dashboardResponse.json();
  expect(dashboard.demo).toBe(false);
  expect(dashboard.kpis.measured_energy_kwh).toBe(42.5);
  expect(dashboard.kpis.estimated_energy_kwh).toBe(1.5);
  expect(dashboard.kpis.carbon_kg).toBeNull();

  await page.goto("/dashboard");
  await expect(page.getByText("42.5 kWh", { exact: true })).toBeVisible();
  await expect(page.getByText("1.5 kWh", { exact: true })).toBeVisible();
  await expect(page.getByText("29.7 kg CO₂e", { exact: true }).first()).toBeVisible();

  await page.goto("/energy");
  await expect(page.getByRole("heading", { name: "Energy analytics" })).toBeVisible();
  await page.getByLabel("Department").selectOption("Engineering");
  await page.getByLabel("Start date").fill("2026-06-01");
  await page.getByLabel("End date").fill("2026-06-01");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByText("40 kWh", { exact: true })).toBeVisible();

  await page.goto("/carbon");
  await page.getByLabel("Reporting region").fill("QA-REGION");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByRole("heading", { name: "QA-REGION carbon results" })).toBeVisible();
  await expect(page.getByText("28.688 kg", { exact: true })).toBeVisible();
  await expect(page.getByText("1.013 kg", { exact: true })).toBeVisible();

  await page.goto("/data-import");
  await page.getByLabel("Choose a CSV, XLSX, or XLS file").setInputFiles({
    name: "duplicate-energy.csv",
    mimeType: "text/csv",
    buffer: csv,
  });
  await page.getByRole("button", { name: "Upload and preview" }).click();
  await page.getByRole("button", { name: "Validate records" }).click();
  await expect(page.locator(".import-ready-count strong")).toHaveText("0");
  await expect(page.getByText(/valid rows match records already in your organization/)).toBeVisible();
  await expect(page.getByRole("button", { name: /Finish review.*0 rows ready/ })).toBeDisabled();
  await page.getByLabel("Import only valid rows and skip rows with errors.").check();
  await expect(page.getByRole("heading", { name: "Analysis ready" })).toHaveCount(0);
  const duplicateUpload = await request.post("/api/uploads", {
    headers,
    multipart: { file: { name: "phase4-duplicate.csv", mimeType: "text/csv", buffer: csv } },
  });
  expect(duplicateUpload.status()).toBe(201);
  const duplicateId = (await duplicateUpload.json()).upload_id;
  expect((await request.post(`/api/uploads/${duplicateId}/preview`, {
    headers,
    data: { sheet_name: "CSV" },
  })).status()).toBe(200);
  const duplicateValidation = await request.post(`/api/uploads/${duplicateId}/validate`, {
    headers,
    data: { measurement_type_default: "unclassified" },
  });
  expect(duplicateValidation.status()).toBe(200);
  expect((await duplicateValidation.json()).importable_count).toBe(0);
  const duplicateConfirmation = await request.post(`/api/uploads/${duplicateId}/confirm`, {
    headers,
    data: { allow_partial: true },
  });
  expect(duplicateConfirmation.status()).toBe(200);
  expect((await duplicateConfirmation.json()).imported_count).toBe(0);

  const detection = await request.post("/api/investigations/detect", { headers, data: {} });
  expect(detection.status()).toBe(200);
  expect((await detection.json()).detected_count).toBeGreaterThan(0);
  await page.goto("/insights");
  await expect(page.getByRole("heading", { name: "Insights", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "What happened?" }).first()).toBeVisible();
  await expect(page.getByText("Measured whole-device energy").first()).toBeVisible();

  await page.goto("/recommendations");
  await page.getByRole("button", { name: "Generate recommendations" }).click();
  await expect(page.locator(".notice.success")).toContainText("new evidence-based recommendation");
  await expect(page.getByText("Potential energy savings").first()).toBeVisible();
  await expect(page.getByText(/potential estimate, not a guaranteed or measured saving/).first()).toBeVisible();

  await page.goto("/assistant");
  await page.getByLabel("Message").fill("What is our total energy consumption?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/42\.5 kWh measured.*1\.5 kWh estimated/)).toBeVisible();
  await expect(page.getByText("Answered from organization data")).toBeVisible();
  await page.getByLabel("Message").fill("Explain a general sustainability accounting concept.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("alert")).toContainText(/Gemini data sharing is disabled/i);

  await page.goto("/reports");
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Create and download PDF" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/carbontrace-.*\.pdf$/);
  await expect(page.getByRole("status")).toContainText("Your report is ready");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard");
  const openMenu = page.getByRole("button", { name: "Open navigation menu" });
  await expect(openMenu).toBeVisible();
  await openMenu.click();
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await page.getByRole("link", { name: "Upload Data" }).click();
  await expect(page).toHaveURL(/\/data-import$/);
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.setViewportSize({ width: 768, height: 1024 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.evaluate(() => localStorage.setItem("carbontrace_token", "expired.invalid.token"));
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
  expect(pageErrors).toEqual([]);
});

test("import and service failures show recovery messages instead of false success", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Error Scenario Tester");
  await page.getByLabel("Organization").fill("Error Scenario Workspace");
  await page.getByLabel("Work email").fill("phase-four-errors@example.com");
  await page.getByLabel("Password").fill("controlled-test-password-2026");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.goto("/data-import");

  await page.getByLabel("Choose a CSV, XLSX, or XLS file").setInputFiles({
    name: "unsupported.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("not a supported spreadsheet"),
  });
  await expect(page.getByRole("alert")).toContainText("Choose a CSV, XLSX, or XLS file.");

  await page.getByLabel("Choose a CSV, XLSX, or XLS file").setInputFiles({
    name: "invalid.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: Buffer.from("invalid workbook"),
  });
  await page.getByRole("button", { name: "Upload and preview" }).click();
  await expect(page.getByRole("alert")).toContainText("XLSX file signature is invalid");
  await expect(page.getByRole("heading", { name: "Analysis ready" })).toHaveCount(0);

  await page.getByLabel("Choose a CSV, XLSX, or XLS file").setInputFiles({
    name: "empty.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("device_id,timestamp,energy_kwh\n"),
  });
  await page.getByRole("button", { name: "Upload and preview" }).click();
  await expect(page.getByText(/column headers but no data rows/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Validate records" })).toBeDisabled();

  await page.route("**/api/analytics/energy", (route) => route.abort());
  await page.goto("/energy");
  await expect(page.getByRole("alert")).toContainText("Energy analytics could not be loaded");
});
