import type { OcrResponse, OutputFormat } from "./types";

const escapeHtml = (value: string): string =>
  value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");

export interface UiElements {
  form: HTMLFormElement;
  fileInput: HTMLInputElement;
  submitButton: HTMLButtonElement;
  previewArea: HTMLDivElement;
  statusText: HTMLParagraphElement;
  markdownPanel: HTMLElement;
  jsonPanel: HTMLPreElement;
  latexPanel: HTMLPreElement;
  imageLinksPanel: HTMLDivElement;
  outputMeta: HTMLParagraphElement;
  tabMarkdown: HTMLButtonElement;
  tabJson: HTMLButtonElement;
  tabLatex: HTMLButtonElement;
  tabImageLinks: HTMLButtonElement;
  copyButton: HTMLButtonElement;
  downloadButton: HTMLButtonElement;
}

let activePreviewUrl: string | null = null;

const requireElement = <T extends Element>(selector: string): T => {
  const found = document.querySelector(selector);
  if (!found) {
    throw new Error(`Missing required element: ${selector}`);
  }
  return found as T;
};

export const getUiElements = (): UiElements => ({
  form: requireElement<HTMLFormElement>("#ocr-form"),
  fileInput: requireElement<HTMLInputElement>("#file-input"),
  submitButton: requireElement<HTMLButtonElement>("#submit-button"),
  previewArea: requireElement<HTMLDivElement>("#preview-area"),
  statusText: requireElement<HTMLParagraphElement>("#status-text"),
  markdownPanel: requireElement<HTMLElement>("#markdown-panel"),
  jsonPanel: requireElement<HTMLPreElement>("#json-panel"),
  latexPanel: requireElement<HTMLPreElement>("#latex-panel"),
  imageLinksPanel: requireElement<HTMLDivElement>("#image-links-panel"),
  outputMeta: requireElement<HTMLParagraphElement>("#output-meta"),
  tabMarkdown: requireElement<HTMLButtonElement>("#tab-markdown"),
  tabJson: requireElement<HTMLButtonElement>("#tab-json"),
  tabLatex: requireElement<HTMLButtonElement>("#tab-latex"),
  tabImageLinks: requireElement<HTMLButtonElement>("#tab-image-links"),
  copyButton: requireElement<HTMLButtonElement>("#copy-button"),
  downloadButton: requireElement<HTMLButtonElement>("#download-button")
});

interface TabMapping {
  tab: HTMLButtonElement;
  panel: HTMLElement;
}

const getTabMap = (elements: UiElements): Record<OutputFormat, TabMapping> => ({
  markdown: { tab: elements.tabMarkdown, panel: elements.markdownPanel },
  json: { tab: elements.tabJson, panel: elements.jsonPanel },
  latex: { tab: elements.tabLatex, panel: elements.latexPanel },
  image_links: { tab: elements.tabImageLinks, panel: elements.imageLinksPanel }
});

export const showTab = (elements: UiElements, format: OutputFormat): void => {
  const tabMap = getTabMap(elements);

  for (const [key, mapping] of Object.entries(tabMap) as [OutputFormat, TabMapping][]) {
    const isActive = key === format;
    mapping.tab.classList.toggle("is-active", isActive);
    mapping.tab.setAttribute("aria-selected", String(isActive));
    mapping.panel.classList.toggle("is-hidden", !isActive);
  }
};

export const setStatus = (
  elements: UiElements,
  message: string,
  tone: "default" | "success" | "error" = "default"
): void => {
  elements.statusText.textContent = message;
  elements.statusText.dataset.tone = tone;
};

export const setPending = (elements: UiElements, pending: boolean): void => {
  elements.submitButton.disabled = pending;
  elements.fileInput.disabled = pending;
  elements.submitButton.textContent = pending ? "Running OCR..." : "Run OCR";
  if (pending) {
    elements.copyButton.disabled = true;
    elements.downloadButton.disabled = true;
  }
};

export const renderPreview = (elements: UiElements, file: File): void => {
  if (activePreviewUrl) {
    URL.revokeObjectURL(activePreviewUrl);
    activePreviewUrl = null;
  }

  const objectUrl = URL.createObjectURL(file);
  activePreviewUrl = objectUrl;
  elements.previewArea.innerHTML = "";

  if (file.type.startsWith("image/")) {
    const img = document.createElement("img");
    img.src = objectUrl;
    img.alt = "Selected upload preview";
    img.className = "preview-image";
    elements.previewArea.appendChild(img);
    return;
  }

  if (file.type === "application/pdf") {
    const embed = document.createElement("embed");
    embed.src = objectUrl;
    embed.type = "application/pdf";
    embed.className = "preview-pdf";
    elements.previewArea.appendChild(embed);
    return;
  }

  elements.previewArea.textContent = "Preview unavailable for this file type.";
  URL.revokeObjectURL(objectUrl);
};

const renderMarkdown = (markdown: string): string => {
  if (markdown.trim().length === 0) {
    return `<p class="empty-output">No markdown output returned.</p>`;
  }
  return `<pre class="markdown-pre">${escapeHtml(markdown)}</pre>`;
};

const renderImageLinks = (links: string[]): string => {
  if (links.length === 0) {
    return `<p class="empty-output">No image links found in the document.</p>`;
  }
  return links
    .map(
      (url) =>
        `<div class="image-link-item"><a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(url)}</a></div>`
    )
    .join("");
};

export const renderOutput = (elements: UiElements, response: OcrResponse): void => {
  elements.markdownPanel.innerHTML = renderMarkdown(response.markdown);
  elements.jsonPanel.textContent = JSON.stringify(response.json_output, null, 2);
  elements.latexPanel.textContent = response.latex || "(No LaTeX formulas found.)";
  elements.imageLinksPanel.innerHTML = renderImageLinks(response.image_links);
  elements.outputMeta.textContent = `${response.filename} · ${response.duration_ms.toFixed(0)} ms`;
};

export const updateActionButtons = (
  elements: UiElements,
  response: OcrResponse | null,
  activeFormat: OutputFormat
): void => {
  const content = getFormatContent(response, activeFormat);
  const hasContent = content.trim().length > 0;
  elements.copyButton.disabled = !hasContent;
  elements.downloadButton.disabled = !hasContent;
};

export const getFormatContent = (response: OcrResponse | null, format: OutputFormat): string => {
  if (!response) return "";

  switch (format) {
    case "markdown":
      return response.markdown;
    case "json":
      return JSON.stringify(response.json_output, null, 2);
    case "latex":
      return response.latex;
    case "image_links":
      return response.image_links.join("\n");
  }
};

const FORMAT_EXTENSIONS: Record<OutputFormat, string> = {
  markdown: ".md",
  json: ".json",
  latex: ".tex",
  image_links: ".txt"
};

const FORMAT_MIME: Record<OutputFormat, string> = {
  markdown: "text/markdown;charset=utf-8",
  json: "application/json;charset=utf-8",
  latex: "application/x-latex;charset=utf-8",
  image_links: "text/plain;charset=utf-8"
};

export const downloadOutput = (filename: string, content: string, format: OutputFormat): void => {
  const safeStem = filename.replace(/\.[^.]+$/, "") || "ocr-result";
  const ext = FORMAT_EXTENSIONS[format];
  const mime = FORMAT_MIME[format];

  const blob = new Blob([content], { type: mime });
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = `${safeStem}${ext}`;
  anchor.click();
  URL.revokeObjectURL(objectUrl);
};
