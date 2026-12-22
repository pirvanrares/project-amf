let goalInitialized = false;

function esc(str) {
  const d = document.createElement("div");
  d.textContent = str == null ? "" : String(str);
  return d.innerHTML;
}

function highlightMentions(text) {
  return esc(text).replace(/(@[A-Za-z0-9_]+)/g, '<span class="mention">$1</span>');
}

async function pollState() {
  try {
    const res = await fetch("/api/state");
    const data = await res.json();

    document.getElementById("roomBadge").textContent = data.room;
    document.getElementById("roomTitle").textContent = data.room;
    document.getElementById("exposureLink").href = data.exposure_url || "http://localhost:8080";

    if (!goalInitialized && data.default_goal) {
      document.getElementById("goalInput").value = data.default_goal;
      document.getElementById("modeSelect").value = data.default_mode || "demo";
      goalInitialized = true;
    }

    const badge = document.getElementById("statusBadge");
    const btn = document.getElementById("runBtn");
    if (data.running) {
      badge.className = "status-badge running";
      badge.textContent = "RUNNING";
      btn.disabled = true;
    } else if (data.report && data.report.success) {
      badge.className = "status-badge passed";
      badge.textContent = "VERIFIED";
      btn.disabled = false;
    } else if (data.report && !data.report.success) {
      badge.className = "status-badge failed";
      badge.textContent = "FAILED";
      btn.disabled = false;
    } else {
      badge.className = "status-badge idle";
      badge.textContent = "IDLE";
      btn.disabled = false;
    }

    const fb = document.getElementById("runFeedback");
    if (data.last_error) {
      fb.className = "feedback err";
      fb.textContent = "Error: " + data.last_error;
    }

    document.getElementById("agentCards").innerHTML = (data.agents || []).map((a) => `
      <div class="agent-card ${esc(a.role)}">
        <div class="agent-top">
          <span class="agent-name">${esc(a.name)}</span>
          <span class="agent-role">${esc(a.role)}</span>
        </div>
        <div class="agent-model">${esc(a.model)}</div>
      </div>
    `).join("");

    const msgs = data.messages || [];
    document.getElementById("msgCount").textContent = `${msgs.length} message(s)`;
    document.getElementById("roomFeed").innerHTML = msgs.length
      ? msgs.map((m) => `
          <div class="msg ${esc(m.role)}">
            <div class="msg-head">
              <span class="msg-sender">${esc(m.sender)} <span class="agent-role">${esc(m.phase)}</span></span>
              <span class="msg-meta">${esc(m.timestamp || "")}</span>
            </div>
            <div class="msg-body">${highlightMentions(m.text)}</div>
          </div>
        `).join("")
      : '<div class="muted">No messages yet. Trigger the factory pipeline to stream handoffs.</div>';

    const rep = data.report;
    const metricsEl = document.getElementById("runMetrics");
    if (rep && rep.check) {
      metricsEl.innerHTML = `
        <div class="metric-box">
          <div class="metric-label">Tests Passed</div>
          <div class="metric-val">${rep.check.tests_passed}/${rep.check.tests_total}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Attempts</div>
          <div class="metric-val">${rep.attempts_used}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Blocking Sec</div>
          <div class="metric-val">${rep.check.blocking_count}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Elapsed</div>
          <div class="metric-val">${Math.round(rep.elapsed_ms)} ms</div>
        </div>
      `;
      document.getElementById("reportPre").textContent = JSON.stringify(rep, null, 2);
    }

    if (data.factory_md) {
      document.getElementById("factoryPre").textContent = data.factory_md;
    }
  } catch (err) {
    console.error("Failed polling state", err);
  }
}

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.getAttribute("data-tab") === "factory" ? "tabFactory" : "tabReport";
    document.getElementById(target).classList.add("active");
  });
});

document.getElementById("runForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fb = document.getElementById("runFeedback");
  fb.className = "feedback";
  fb.textContent = "Dispatching objective to @PlannerAgent...";
  const res = await fetch("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      goal: document.getElementById("goalInput").value.trim(),
      mode: document.getElementById("modeSelect").value,
      demo_self_heal: document.getElementById("selfHealToggle").checked,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    fb.className = "feedback err";
    fb.textContent = data.error || "Could not start run.";
    return;
  }
  fb.textContent = "Autonomous pipeline started.";
  setTimeout(pollState, 300);
});

pollState();
setInterval(pollState, 1500);
