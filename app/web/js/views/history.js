/**
 * History Workspace View - Apple Pro Aesthetic.
 */

import { api } from "../api.js";
import { ICONS, showToast, formatBytes, escapeHtml } from "../ui.js";

export function initHistoryView() {
  const container = document.getElementById("view-history");
  if (!container) return;

  renderHistoryView(container);
  setupListeners(container);
}

function renderHistoryView(container) {
  container.innerHTML = `
    <div style="display: flex; flex-direction: column; gap: var(--space-4); max-width: 1040px; margin: 0 auto; width: 100%;">
      <!-- Header -->
      <div style="display: flex; align-items: center; justify-content: space-between;">
        <div>
          <h2>Activity & Conversion History</h2>
          <p style="font-size: var(--font-size-xs); color: var(--text-muted); margin-top: 2px;">
            Local SQLite audit records · Source files and conversions remain 100% on this computer
          </p>
        </div>
        <div style="display: flex; gap: var(--space-2);">
          <button id="hist-btn-refresh" class="btn btn-secondary btn-sm">
            <span style="width: 13px; height: 13px;">${ICONS.refresh}</span> Refresh
          </button>
          <button id="hist-btn-clear" class="btn btn-danger btn-sm">
            <span style="width: 13px; height: 13px;">${ICONS.trash}</span> Clear History
          </button>
        </div>
      </div>

      <div class="table-container">
        <table class="data-table">
          <thead>
            <tr>
              <th>Source File</th>
              <th>Target</th>
              <th>Engine</th>
              <th>Status</th>
              <th>Duration</th>
              <th>Output Size</th>
              <th style="text-align: right;">Action</th>
            </tr>
          </thead>
          <tbody id="hist-table-body">
            <tr>
              <td colspan="7" style="text-align: center; color: var(--text-muted); padding: var(--space-8);">
                Loading history...
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function setupListeners(container) {
  const refreshBtn = container.querySelector("#hist-btn-refresh");
  const clearBtn = container.querySelector("#hist-btn-clear");

  refreshBtn.addEventListener("click", loadHistoryData);
  let confirmClear = false;
  let confirmTimer = null;
  clearBtn.addEventListener("click", async () => {
    if (!confirmClear) {
      confirmClear = true;
      clearBtn.textContent = "Sure? Click again";
      confirmTimer = setTimeout(() => {
        confirmClear = false;
        clearBtn.innerHTML = `<span style="width: 13px; height: 13px;">${ICONS.trash}</span> Clear History`;
      }, 4000);
      return;
    }
    clearTimeout(confirmTimer);
    confirmClear = false;
    clearBtn.innerHTML = `<span style="width: 13px; height: 13px;">${ICONS.trash}</span> Clear History`;
    await api.clearHistory();
    showToast("Conversion history cleared.", "info");
    loadHistoryData();
  });

  loadHistoryData();
}

export async function loadHistoryData() {
  const tbody = document.getElementById("hist-table-body");
  if (!tbody) return;

  try {
    const entries = await api.getHistory(100);
    if (!entries || entries.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="7" style="text-align: center; color: var(--text-muted); padding: var(--space-8);">
            No conversion history yet. Completed conversions will appear here.
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = "";
    entries.forEach(item => {
      const tr = document.createElement("tr");
      const srcName = item.source_name ?? item.source_path?.split(/[\\/]/).pop() ?? "--";
      const targetName = item.target_name ?? item.target_path;
      const statusBadge = item.status === "completed"
        ? `<span class="badge badge-success">Completed</span>`
        : `<span class="badge badge-danger">Failed</span>`;

      const durStr = item.duration_seconds ? `${item.duration_seconds.toFixed(2)}s` : "--";
      const sizeStr = item.output_size_bytes ? formatBytes(item.output_size_bytes) : "--";

      let actionHtml = "";
      if (targetName) {
        actionHtml = `
          <button class="btn btn-secondary btn-sm hist-open-folder" data-job-id="${escapeHtml(item.id)}" title="Reveal in folder">
            <span style="width: 13px; height: 13px;">${ICONS.folder}</span>
          </button>
        `;
      }

      tr.innerHTML = `
        <td>
          <span style="font-weight: 500; color: var(--text-primary);">${escapeHtml(srcName)}</span>
        </td>
        <td><span class="badge badge-primary">${escapeHtml((item.target_format || "").toUpperCase())}</span></td>
        <td><span style="color: var(--text-muted); font-size: 11.5px;">${escapeHtml(item.engine || '--')}</span></td>
        <td>${statusBadge}</td>
        <td><span style="font-family: var(--font-family-mono); font-size: 11.5px; color: var(--text-secondary);">${durStr}</span></td>
        <td><span style="font-size: 11.5px; color: var(--text-secondary);">${sizeStr}</span></td>
        <td style="text-align: right;">${actionHtml}</td>
      `;

      const folderBtn = tr.querySelector(".hist-open-folder");
      if (folderBtn) {
        folderBtn.addEventListener("click", () => {
          api.openFolder(folderBtn.getAttribute("data-job-id")).catch(err => {
            showToast(`Could not open folder: ${err.message}`, "error");
          });
        });
      }

      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error("Failed to load history:", err);
    tbody.innerHTML = `
      <tr>
        <td colspan="7" style="text-align: center; color: var(--color-danger); padding: var(--space-8);">
          Failed to load history: ${escapeHtml(err.message)}
        </td>
      </tr>
    `;
  }
}
