export type OutputFormat = "markdown" | "json" | "latex" | "image_links";

export interface OcrResponse {
  markdown: string;
  json_output: unknown;
  latex: string;
  image_links: string[];
  filename: string;
  duration_ms: number;
}

export interface OcrRequest {
  file: File;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  model: string;
  ollama_reachable: boolean;
}
