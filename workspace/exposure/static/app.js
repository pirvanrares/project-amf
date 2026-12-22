const state = {
  items: [],
};

const SEV_COLORS = {
  CRITICAL: "#f43f5e",
  HIGH: "#fb923c",
  MEDIUM: "#fbbf24",
  LOW: "#60a5fa",
};

function esc(value) {
  const d = document.createElement("div");
  d.textContent = value == null ? "" : String(value);
  return d.innerHTML;
}

async function fetchSummary() {
  const res = await fetch("/api/summary");
  const data = await res.json();
  document.getElementById("kpiScore").textContent = data.posture_score;
  document.getElementById("kpiUnresolved").textContent = data.unresolved;
  document.getElementById("kpiRate").textContent = data.remediation_rate + "%";
  document.getElementById("kpiCvss").textContent = data.avg_cvss.toFixed(1);

  const container = document.getElementById("severityBars");
  const maxVal = Math.max(1, ...Object.values(data.by_severity));
  container.innerHTML = ["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((sev) => {
    const count = data.by_severity[sev] || 0;
    const pct = Math.round((count / maxVal) * 100);
    return `
      <div class="bar-row">
        <span>${sev}</span>
        <div class="bar-track">
          <div class="bar-fill" style="width:${pct}%;background:${SEV_COLORS[sev]}"></div>
        </div>
        <span>${count}</span>
      </div>`;
  }).join("");
}

async function fetchItems() {
  const q = document.getElementById("searchInput").value.trim();
  const severity = document.getElementById("severityFilter").value;
  const status = document.getElementById("statusFilter").value;
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (severity) params.set("severity", severity);
  if (status) params.set("status", status);

  const res = await fetch("/api/vulnerabilities?" + params.toString());
  const data = await res.json();
  state.items = data.items || [];
  renderTable();
}

function renderTable() {
  const tbody = document.getElementById("vulnRows");
  if (!state.items.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="muted">No vulnerabilities match current filters.</td></tr>';
    return;
  }
  tbody.innerHTML = state.items.map((item) => {
    const loc = item.file_path
      ? `${esc(item.file_path)}${item.line_no ? ":" + esc(item.line_no) : ""}`
      : esc(item.asset);
    const opts = ["open", "triaged", "mitigated", "verified"].map(
      (st) => `<option value="${st}" ${item.status === st ? "selected" : ""}>${st}</option>`
    ).join("");
    return `
      <tr>
        <td><strong>${esc(item.vuln_key)}</strong></td>
        <td>
          <div>${esc(item.title)}</div>
          <div class="muted">${esc(item.recommendation || "")}</div>
        </td>
        <td><span class="pill ${esc(item.severity)}">${esc(item.severity)}</span></td>
        <td>${Number(item.cvss).toFixed(1)}</td>
        <td><div>${esc(item.asset)}</div><div class="muted">${loc}</div></td>
        <td>
          <select class="status-sel" data-id="${item.id}">${opts}</select>
        </td>
      </tr>`;
  }).join("");

  tbody.querySelectorAll(".status-sel").forEach((sel) => {
    sel.addEventListener("change", async (e) => {
      const id = e.target.getAttribute("data-id");
      const status = e.target.value;
      await fetch(`/api/vulnerabilities/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      await fetchSummary();
    });
  });
}

async function refreshAll() {
  await Promise.all([fetchSummary(), fetchItems()]);
}

document.getElementById("btnRefresh").addEventListener("click", refreshAll);
document.getElementById("searchInput").addEventListener("input", fetchItems);
document.getElementById("severityFilter").addEventListener("change", fetchItems);
document.getElementById("statusFilter").addEventListener("change", fetchItems);

document.getElementById("scanForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const target = document.getElementById("scanTarget").value.trim();
  const fb = document.getElementById("scanFeedback");
  fb.className = "feedback";
  fb.textContent = "Scanning...";
  try {
    const res = await fetch("/api/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_path: target }),
    });
    const data = await res.json();
    if (!res.ok) {
      fb.className = "feedback err";
      fb.textContent = data.error || "Scan failed.";
      return;
    }
    fb.textContent = `Scan complete: ${data.count} finding(s) recorded from ${target}.`;
    await refreshAll();
  } catch (err) {
    fb.className = "feedback err";
    fb.textContent = "Network error while scanning.";
  }
});

refreshAll();
