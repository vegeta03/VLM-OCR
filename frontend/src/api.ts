import type { HealthResponse, OcrRequest, OcrResponse } from "./types";

const DEFAULT_API_BASE = "http://localhost:8000";

const getApiBase = (): string => {
  const envValue = process.env.PUBLIC_API_BASE;
  if (typeof envValue === "string" && envValue.trim().length > 0) {
    return envValue.trim().replace(/\/$/, "");
  }
  return DEFAULT_API_BASE;
};

const API_BASE = getApiBase();

const parseApiError = async (response: Response): Promise<string> => {
  try {
    const payload = (await response.json()) as { detail?: string };
    if (typeof payload.detail === "string" && payload.detail.length > 0) {
      return payload.detail;
    }
  } catch {
    // Fall through to status message.
  }
  return `Request failed with status ${response.status}`;
};

export const checkHealth = async (): Promise<HealthResponse> => {
  const response = await fetch(`${API_BASE}/api/health`);
  if (!response.ok) {
    throw new Error(await parseApiError(response));
  }
  return (await response.json()) as HealthResponse;
};

export const runOcr = async (request: OcrRequest): Promise<OcrResponse> => {
  const body = new FormData();
  body.append("file", request.file);

  const response = await fetch(`${API_BASE}/api/ocr`, {
    method: "POST",
    body
  });

  if (!response.ok) {
    throw new Error(await parseApiError(response));
  }

  return (await response.json()) as OcrResponse;
};

export const getApiBaseUrl = (): string => API_BASE;
