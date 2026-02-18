import { checkHealth, getApiBaseUrl, runOcr } from "./api";
import {
  downloadOutput,
  getFormatContent,
  getUiElements,
  renderOutput,
  renderPreview,
  setPending,
  setStatus,
  showTab,
  updateActionButtons
} from "./ui";
import type { OcrResponse, OutputFormat } from "./types";

const elements = getUiElements();

let latestResult: OcrResponse | null = null;
let activeFormat: OutputFormat = "markdown";

const init = async (): Promise<void> => {
  showTab(elements, activeFormat);
  setStatus(elements, `Backend: ${getApiBaseUrl()}`);

  try {
    const health = await checkHealth();
    if (health.status === "ok") {
      setStatus(elements, `Ready. Ollama model: ${health.model}`, "success");
    } else {
      setStatus(elements, "Backend reachable, but Ollama/model check is degraded.", "error");
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown backend error";
    setStatus(elements, `Cannot reach backend: ${message}`, "error");
  }
};

elements.fileInput.addEventListener("change", () => {
  const selected = elements.fileInput.files?.[0];
  if (!selected) {
    return;
  }
  renderPreview(elements, selected);
  setStatus(elements, `${selected.name} selected (${Math.ceil(selected.size / 1024)} KB)`);
});

elements.form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const selectedFile = elements.fileInput.files?.[0];
  if (!selectedFile) {
    setStatus(elements, "Select an image or PDF first.", "error");
    return;
  }

  setPending(elements, true);
  setStatus(elements, "Running OCR...");

  try {
    const response = await runOcr({ file: selectedFile });

    latestResult = response;
    renderOutput(elements, response);
    activeFormat = "markdown";
    showTab(elements, activeFormat);
    updateActionButtons(elements, latestResult, activeFormat);
    setStatus(elements, `OCR complete in ${response.duration_ms.toFixed(0)} ms.`, "success");
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown OCR failure";
    setStatus(elements, `OCR failed: ${message}`, "error");
  } finally {
    setPending(elements, false);
  }
});

const switchTab = (format: OutputFormat): void => {
  activeFormat = format;
  showTab(elements, format);
  updateActionButtons(elements, latestResult, activeFormat);
};

elements.tabMarkdown.addEventListener("click", () => switchTab("markdown"));
elements.tabJson.addEventListener("click", () => switchTab("json"));
elements.tabLatex.addEventListener("click", () => switchTab("latex"));
elements.tabImageLinks.addEventListener("click", () => switchTab("image_links"));

elements.copyButton.addEventListener("click", async () => {
  if (!latestResult) {
    setStatus(elements, "Run OCR before copying output.", "error");
    return;
  }
  const content = getFormatContent(latestResult, activeFormat);
  try {
    await navigator.clipboard.writeText(content);
    setStatus(elements, `${activeFormat} output copied to clipboard.`, "success");
  } catch {
    setStatus(elements, "Clipboard write failed in this browser context.", "error");
  }
});

elements.downloadButton.addEventListener("click", () => {
  if (!latestResult) {
    setStatus(elements, "Run OCR before downloading output.", "error");
    return;
  }
  const content = getFormatContent(latestResult, activeFormat);
  downloadOutput(latestResult.filename, content, activeFormat);
});

void init();
