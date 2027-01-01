import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

async function openFile(page: Page, name: string, content: string | Buffer) {
  await page.goto("/sources/preview");
  await page.getByLabel("Source file", { exact: true }).setInputFiles({
    name, mimeType: name.endsWith(".pdf") ? "application/pdf" : name.endsWith(".html") ? "text/html" : "text/plain",
    buffer: Buffer.from(content),
  });
  await page.getByLabel("Source ID", { exact: true }).fill("FIXTURE-001");
  if (!name.endsWith(".pdf")) await page.getByLabel("Original source URL").fill("https://ccri.example/overview");
}

function pdfFixture(empty = false) {
  const stream = (text: string) => {
    const content = `BT /F1 12 Tf 30 750 Td (${text}) Tj ET`;
    return `<< /Length ${content.length} >>\nstream\n${content}\nendstream`;
  };
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    stream(empty ? "" : "First synthetic page"), stream(empty ? "" : "Second synthetic page"),
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = [0];
  objects.forEach((object, index) => { offsets.push(pdf.length); pdf += `${index + 1} 0 obj\n${object}\nendobj\n`; });
  const xref = pdf.length;
  pdf += `xref\n0 8\n0000000000 65535 f \n${offsets.slice(1).map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`).join("")}`;
  return Buffer.from(pdf + `trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
}

test("inspect HTML sections, citations, warnings and download a preview", async ({ page }) => {
  await openFile(page, "themes.html", '<h1 id="overview">Overview</h1><p>Fictional demo.</p><h2 id="themes">Research themes</h2><p>Vision and language.</p><script>window.previewScriptRan=true</script>');
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByTestId("extracted-text")).toContainText("Fictional demo.");
  await page.getByLabel("Section", { exact: true }).selectOption("1");
  await expect(page.getByTestId("extracted-text")).toContainText("Vision and language.");
  await expect(page.getByRole("link", { name: /#themes/ })).toHaveAttribute("href", "https://ccri.example/overview#themes");
  await expect(page.getByLabel("Extraction warnings")).toContainText("Static HTML only");
  expect(await page.evaluate(() => "previewScriptRan" in window)).toBe(false);
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download JSON" }).click();
  const download = await pending;
  const saved = JSON.parse(await readFile((await download.path())!, "utf-8"));
  expect(saved.source.source_key).toBe("FIXTURE-001");
  expect(saved.publication_status).toBe("unpublished");
  expect(saved.units).toHaveLength(2);
  expect(saved.schema_version).toBe("2");
  for (const unit of saved.units) {
    expect(unit.provenance.source).toEqual(saved.source);
    expect(unit.provenance.content_sha256).toBe(saved.content_sha256);
    expect(unit.provenance.input_format).toBe("html");
  }
});

test("inspect PDF pages with a content fingerprint when no URL exists", async ({ page }) => {
  await openFile(page, "synthetic.pdf", pdfFixture());
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByTestId("extracted-text")).toHaveText("First synthetic page");
  await page.getByLabel("Page", { exact: true }).selectOption("1");
  await expect(page.getByTestId("extracted-text")).toHaveText("Second synthetic page");
  await expect(page.getByText(/urn:ccri-upload:sha256:.*#page=2/)).toBeVisible();
});

test("show extraction failures and clear old reports when metadata changes", async ({ page }) => {
  await openFile(page, "broken.pdf", "%PDF-broken");
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByRole("region", { name: "Extraction preview" }).getByRole("alert")).toContainText("MALFORMED_PDF");
  await expect(page.getByRole("region", { name: "Extraction preview" }).getByRole("alert")).toContainText("export a fresh PDF");
  await expect(page.getByTestId("extracted-text")).toHaveCount(0);
  await page.getByLabel("Source ID", { exact: true }).fill("FIXTURE-002");
  await expect(page.getByRole("region", { name: "Extraction preview" }).getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Download JSON" })).toHaveCount(0);
});

test("render copied markup as plain text", async ({ page }) => {
  const markup = '<img src=x onerror="window.previewScriptRan=true"><script>window.previewScriptRan=true</script>';
  await openFile(page, "copied.txt", markup);
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByTestId("extracted-text")).toHaveText(markup);
  await expect(page.getByTestId("extracted-text").locator("img, script")).toHaveCount(0);
  expect(await page.evaluate(() => "previewScriptRan" in window)).toBe(false);
});

test("recover from network failure without retaining an old preview", async ({ page }) => {
  await openFile(page, "copied.txt", "A useful source.");
  await page.route("**/extraction/preview", (route) => route.abort());
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByRole("region", { name: "Extraction preview" }).getByRole("alert")).toContainText("Cannot reach");
  await page.unroute("**/extraction/preview");
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByTestId("extracted-text")).toHaveText("A useful source.");
});

test("cancel a pending preview and ignore its late response", async ({ page }) => {
  await openFile(page, "copied.txt", "A useful source.");
  let release: () => void = () => {};
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/extraction/preview", async (route) => {
    await pending;
    await route.abort().catch(() => {});
  });
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByRole("button", { name: "Cancel", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  release();
  await expect(page.getByRole("button", { name: "Preview extraction", exact: true })).toBeEnabled();
  await expect(page.getByTestId("extracted-text")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Extraction preview" }).getByRole("alert")).toHaveCount(0);
});

test("mobile layout stays inside the viewport", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await openFile(page, "copied.txt", "A useful source.");
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByTestId("extracted-text")).toHaveText("A useful source.");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("unsupported files stay blocked after editing metadata and recover with a supported file", async ({ page }) => {
  let uploads = 0;
  page.on("request", (request) => { if (request.url().endsWith("/extraction/preview") && request.method() === "POST") uploads++; });
  await openFile(page, "document.docx", "synthetic unsupported document");
  const alert = page.getByRole("region", { name: "Extraction preview" }).getByRole("alert");
  await expect(alert).toContainText("unsupported");
  await expect(page.getByRole("button", { name: "Preview extraction", exact: true })).toBeDisabled();
  await page.getByLabel("Source ID", { exact: true }).fill("FIXTURE-002");
  await expect(alert).toContainText("Export");
  expect(uploads).toBe(0);
  await page.getByLabel("Source file", { exact: true }).setInputFiles({ name: "valid.txt", mimeType: "text/plain", buffer: Buffer.from("Useful text.") });
  await expect(alert).toHaveCount(0);
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  await expect(page.getByTestId("extracted-text")).toHaveText("Useful text.");
});

test("empty files show a specific message before any upload", async ({ page }) => {
  await openFile(page, "empty.txt", "");
  await expect(page.getByRole("region", { name: "Extraction preview" }).getByRole("alert")).toContainText("file is empty");
  await expect(page.getByRole("button", { name: "Preview extraction", exact: true })).toBeDisabled();
});

test("PDFs without text show OCR guidance and a downloadable failure report", async ({ page }) => {
  await openFile(page, "blank.pdf", pdfFixture(true));
  await page.getByRole("button", { name: "Preview extraction", exact: true }).click();
  const alert = page.getByRole("region", { name: "Extraction preview" }).getByRole("alert");
  await expect(alert).toContainText("No readable text found");
  await expect(alert).toContainText("OCR");
  await expect(page.getByTestId("extracted-text")).toHaveCount(0);
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download JSON" }).click();
  const file = await (await pending).path();
  const report = JSON.parse(await readFile(file!, "utf-8"));
  expect(report.status).toBe("failed"); expect(report.units).toEqual([]);
  expect(report.error.suggestion).toContain("OCR");
  expect(report.publication_status).toBe("unpublished");
});
