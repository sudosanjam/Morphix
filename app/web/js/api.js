/**
 * Morphix Frontend API client.
 */

const BASE_URL = "";
const DEFAULT_TIMEOUT_MS = 30000;

function getCsrfToken() {
  const meta = document.querySelector('meta[name="morphix-csrf"]');
  return meta ? meta.getAttribute("content") || "" : "";
}

async function request(endpoint, options = {}) {
  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  // If caller passed their own signal, abort our controller when theirs aborts
  if (options.signal) {
    if (options.signal.aborted) {
      controller.abort();
    } else {
      options.signal.addEventListener("abort", () => controller.abort(), { once: true });
    }
  }

  try {
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    if (["POST", "PUT", "DELETE", "PATCH"].includes(method)) {
      const token = getCsrfToken();
      if (token) headers.set("X-Morphix-Token", token);
    }
    const { timeoutMs: _t, signal: _s, ...fetchOpts } = options;
    const res = await fetch(`${BASE_URL}${endpoint}`, {
      ...fetchOpts,
      signal: controller.signal,
      headers,
    });
    if (!res.ok) {
      let errorDetail = `Request failed: ${res.status}`;
      try {
        const errorJson = await res.json();
        errorDetail = errorJson.detail || errorJson.message || errorDetail;
      } catch (_) {}
      throw new Error(errorDetail);
    }
    return await res.json();
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error(options.signal?.aborted ? "Request aborted" : "Request timed out");
    }
    console.error(`API Error [${endpoint}]:`, err);
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  getHealth: () => request("/api/health"),
  getCapabilities: () => request("/api/capabilities"),
  getTargets: (sourceFormat) => request(`/api/capabilities/targets?source_format=${encodeURIComponent(sourceFormat)}`),
  
  inspectFile: (fileId) => {
    const fd = new FormData();
    fd.append("file_id", fileId);
    return request("/api/inspect", { method: "POST", body: fd });
  },

  uploadFile: (file) => {
    const fd = new FormData();
    fd.append("file", file);
    return request("/api/upload", { method: "POST", body: fd });
  },

  convert: (job) => request("/api/convert", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(job)
  }),

  batchConvert: (items) => request("/api/batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items })
  }),

  imagesToPdf: (imageFileIds, options = {}) => request("/api/pdf/from-images", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      image_file_ids: imageFileIds,
      output_dir_id: options.output_dir_id,
      settings: options.settings || {},
      title: options.title || "combined_images"
    })
  }),

  getJobs: () => request("/api/jobs"),
  getJob: (jobId) => request(`/api/jobs/${jobId}`),
  getJobFiles: (jobId) => request(`/api/jobs/${jobId}/files`),
  cancelJob: (jobId) => request(`/api/jobs/${jobId}/cancel`, { method: "POST" }),
  
  openFolder: (jobId) => {
    const fd = new FormData();
    fd.append("job_id", jobId);
    return request("/api/open-folder", { method: "POST", body: fd });
  },

  getHistory: (limit = 100, offset = 0, status = null, search = null) => {
    const params = new URLSearchParams({ limit, offset });
    if (status) params.append("status", status);
    if (search) params.append("search", search);
    return request(`/api/history?${params.toString()}`);
  },

  clearHistory: () => request("/api/history", { method: "DELETE" }),

  getPresets: (category = null) => {
    const q = category ? `?category=${encodeURIComponent(category)}` : "";
    return request(`/api/presets${q}`);
  },

  createPreset: (presetData) => request("/api/presets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(presetData)
  }),

  deletePreset: (id) => request(`/api/presets/${id}`, { method: "DELETE" }),

  getDiagnostics: () => request("/api/diagnostics"),
  getSettings: () => request("/api/settings"),
  updateSettings: (settings) => request("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings)
  }),

  cleanTemp: () => request("/api/settings/clean-temp", { method: "POST" }),

  getPreviewInfo: (fileId, options = {}) =>
    request(`/api/preview/info?file_id=${encodeURIComponent(fileId)}`, options),

  getPreviewRenderUrl: (fileId, options = {}) => {
    const params = new URLSearchParams({ file_id: fileId });
    if (options.page) params.append("page", options.page);
    if (options.dark_mode) params.append("dark_mode", options.dark_mode);
    if (options.contrast !== undefined) params.append("contrast", options.contrast);
    if (options.dpi) params.append("dpi", options.dpi);
    if (options.max_width) params.append("max_width", options.max_width);
    return `/api/preview/render?${params.toString()}`;
  }
};
