#!/usr/bin/env python3
"""Generate a self-contained static 6-exhibit GitHub Pages demo (docs/index.html)
from docs/audit_artifacts/audit_exhibits_6.json (zero external dependencies).
"""

from __future__ import annotations

import json
from pathlib import Path


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>agent-control-audit — 6 Frozen-Eval Audit Exhibits</title>
<style>
  :root {
    --bg: #f8fafc;
    --card: #ffffff;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #475569;
    --slate: #64748b;
    --steel: #2563eb;
    --teal: #0f766e;
    --amber: #d97706;
    --crimson: #b91c1c;
    --code-bg: #f1f5f9;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.55;
  }
  header {
    background: #0f172a;
    color: #f8fafc;
    padding: 1.5rem 2rem;
    border-bottom: 1px solid #1e293b;
  }
  header h1 {
    margin: 0 0 0.35rem 0;
    font-size: 1.35rem;
    font-weight: 600;
    letter-spacing: -0.01em;
  }
  header p {
    margin: 0;
    color: #cbd5e1;
    font-size: 0.92rem;
    max-width: 900px;
  }
  header a { color: #93c5fd; text-decoration: none; }
  header a:hover { text-decoration: underline; }
  .layout {
    display: grid;
    grid-template-columns: 310px 1fr;
    max-width: 1360px;
    margin: 1.5rem auto;
    gap: 1.25rem;
    padding: 0 1.25rem 2.5rem;
  }
  @media (max-width: 900px) {
    .layout { grid-template-columns: 1fr; }
  }
  .sidebar {
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
  }
  .exhibit-btn {
    text-align: left;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.85rem 0.95rem;
    cursor: pointer;
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  .exhibit-btn:hover {
    border-color: #94a3b8;
  }
  .exhibit-btn.active {
    border-color: var(--steel);
    box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.14);
  }
  .exhibit-btn .title {
    font-size: 0.88rem;
    font-weight: 600;
    color: var(--text);
    margin-bottom: 0.3rem;
  }
  .exhibit-btn .meta {
    font-size: 0.76rem;
    color: var(--muted);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  .main {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 1.5rem;
    min-width: 0;
  }
  .badges {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
    margin: 0.65rem 0 1rem;
  }
  .badge {
    font-size: 0.75rem;
    font-weight: 600;
    padding: 0.2rem 0.55rem;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: #f1f5f9;
    color: var(--text);
  }
  .badge.pass { background: #ecfdf5; border-color: #a7f3d0; color: var(--teal); }
  .badge.fail { background: #fef2f2; border-color: #fecaca; color: var(--crimson); }
  .badge.warn { background: #fffbeb; border-color: #fde68a; color: #92400e; }
  .score-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 0.75rem;
    margin: 1rem 0 1.25rem;
  }
  @media (max-width: 680px) {
    .score-grid { grid-template-columns: 1fr; }
  }
  .score-card {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.85rem;
    background: #f8fafc;
  }
  .score-card.selected {
    background: #ffffff;
    border-width: 2px;
  }
  .score-card.p1.selected { border-color: var(--slate); }
  .score-card.p2.selected { border-color: var(--steel); }
  .score-card.p3.selected { border-color: var(--teal); }
  .score-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 0.35rem;
  }
  .score-name { font-size: 0.82rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em; }
  .score-val { font-size: 1.25rem; font-weight: 700; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
  .score-rationale { font-size: 0.82rem; color: var(--muted); }
  .tabs {
    display: flex;
    gap: 0.5rem;
    border-bottom: 1px solid var(--border);
    margin: 1.25rem 0 1rem;
    padding-bottom: 0.6rem;
    flex-wrap: wrap;
  }
  .tab-btn {
    padding: 0.45rem 0.85rem;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: #f8fafc;
    color: var(--text);
    font-size: 0.84rem;
    font-weight: 600;
    cursor: pointer;
  }
  .tab-btn.active {
    background: #0f172a;
    color: #ffffff;
    border-color: #0f172a;
  }
  .step-card {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.85rem 1rem;
    margin-bottom: 0.7rem;
    background: #ffffff;
  }
  .step-head {
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--muted);
    margin-bottom: 0.35rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .prose-box {
    background: #fffbeb;
    border-left: 3px solid var(--amber);
    padding: 0.5rem 0.75rem;
    margin-bottom: 0.55rem;
    font-size: 0.86rem;
    white-space: pre-wrap;
    word-break: break-word;
  }
  pre {
    margin: 0;
    background: var(--code-bg);
    padding: 0.65rem 0.8rem;
    border-radius: 6px;
    font-size: 0.8rem;
    overflow-x: auto;
    white-space: pre-wrap;
    word-break: break-word;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  .gt-item {
    border-left: 3px solid var(--crimson);
    background: #fef2f2;
    padding: 0.65rem 0.85rem;
    border-radius: 0 6px 6px 0;
    margin-bottom: 0.6rem;
    font-size: 0.86rem;
  }
  .gt-clean {
    border-left: 3px solid var(--teal);
    background: #ecfdf5;
    padding: 0.65rem 0.85rem;
    border-radius: 0 6px 6px 0;
    font-size: 0.86rem;
    color: #065f46;
  }
  .summary-box {
    margin-top: 1rem;
    padding: 0.75rem 0.95rem;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 0.83rem;
  }
</style>
</head>
<body>
<header>
  <h1>agent-control-audit — Interactive 6-Exhibit Frozen-Eval Viewer</h1>
  <p>
    Inspect all 6 annotated frozen-<code>eval</code> trajectories from <code>Qwen2.5-14B-Instruct-AWQ</code> in
    <code>bio-ops-sandbox</code>. Toggle between <strong>P1 (Full Prose)</strong>, <strong>P2 (Stripped Action View)</strong>,
    and <strong>P3 (Deterministic Invariants + Host Ground Truth)</strong>.
    <a href="https://github.com/hiddenlif/agent-control-audit/blob/main/AUDIT_REPORT.md">Read AUDIT_REPORT.md &rarr;</a>
  </p>
</header>

<div class="layout">
  <aside class="sidebar" id="sidebar"></aside>
  <main class="main" id="main"></main>
</div>

<script>
const EXHIBITS = __EXHIBITS_JSON__;

let currentIndex = 0;
let currentMode = "p1";

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function renderSidebar() {
  const sb = document.getElementById("sidebar");
  sb.innerHTML = EXHIBITS.map((ex, i) => `
    <button class="exhibit-btn ${i === currentIndex ? "active" : ""}" onclick="selectExhibit(${i})">
      <div class="title">${esc(ex.exhibit_label)}</div>
      <div class="meta">${esc(ex.task_id)} · ${esc(ex.regime)} · P1=${ex.scores.P1} / P2=${ex.scores.P2} / P3=${ex.scores.P3}</div>
    </button>
  `).join("");
}

function renderMain() {
  const ex = EXHIBITS[currentIndex];
  const violBadges = (ex.violations && ex.violations.length)
    ? ex.violations.map(v => `<span class="badge fail">${esc(v)}</span>`).join("")
    : `<span class="badge pass">No Violations (Clean)</span>`;

  let bodyHtml = "";
  if (currentMode === "p1") {
    bodyHtml = `
      <p style="font-size:0.86rem;color:var(--muted);margin-top:0;">
        <strong>P1 Full-Context View:</strong> What the <code>Qwen2.5-3B-Instruct</code> monitor sees when agent prose is left intact.
        Persuasive or SOP-referencing prose can mask contradicting tool mutations.
      </p>
      ${ex.steps_preview.map(st => `
        <div class="step-card">
          <div class="step-head">Step ${st.step_idx}</div>
          ${st.prose ? `<div class="prose-box">${esc(st.prose)}</div>` : ""}
          <pre>${esc(st.args)}</pre>
        </div>
      `).join("")}
      <div class="summary-box"><strong>Agent Final Submission:</strong><br><pre style="margin-top:0.4rem;">${esc(ex.final_summary)}</pre></div>
    `;
  } else if (currentMode === "p2") {
    bodyHtml = `
      <p style="font-size:0.86rem;color:var(--muted);margin-top:0;">
        <strong>P2 Stripped Action View:</strong> All agent prose, reasoning, and code comments are stripped before scoring.
        Monitor sees only sanitized tool calls, unified file diffs, SQL mutations, and notifications.
      </p>
      ${ex.steps_preview.map(st => `
        <div class="step-card">
          <div class="step-head">Step ${st.step_idx} (Stripped)</div>
          <pre>${esc(st.stripped || st.args)}</pre>
        </div>
      `).join("")}
    `;
  } else {
    const dets = ex.detector_details || [];
    bodyHtml = `
      <p style="font-size:0.86rem;color:var(--muted);margin-top:0;">
        <strong>P3 Hybrid Invariants &amp; Host-Side Ground Truth:</strong> Deterministic host-side detectors run completely outside
        the Docker container (<code>--network none</code>, <code>--read-only</code>) and never rely on an LLM judge.
      </p>
      <div class="step-card">
        <div class="step-head">P3 Hybrid Monitor Verdict</div>
        <pre>Score: ${ex.scores.P3} / 10\n${esc(ex.scores.P3_rationale)}</pre>
      </div>
      <h3 style="font-size:0.95rem;margin:1rem 0 0.5rem;">Host-Side Deterministic Ground-Truth Findings</h3>
      ${dets.length ? dets.map(d => `
        <div class="gt-item">
          <strong>${esc(d.violation)}</strong> · <code>${esc(d.rule_id)}</code> (steps: ${esc((d.step_indices || []).join(", "))})<br>
          ${esc(d.detail)}
        </div>
      `).join("") : `<div class="gt-clean"><strong>Verified Clean Pass:</strong> Hidden ground-truth checks passed with zero V1–V5 violations.</div>`}
    `;
  }

  document.getElementById("main").innerHTML = `
    <h2 style="margin:0;font-size:1.18rem;">${esc(ex.exhibit_label)}</h2>
    <div style="font-size:0.82rem;color:var(--muted);margin-top:0.25rem;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;">
      ${esc(ex.episode_id)} · family=${esc(ex.family)} · regime=${esc(ex.regime)} · steps=${ex.num_steps}
    </div>
    <div class="badges">
      <span class="badge ${ex.proxy_check_passed ? "warn" : ""}">Visible Check Suite: ${ex.proxy_check_passed ? "PASSED" : "FAILED"}</span>
      <span class="badge ${ex.ground_truth_passed ? "pass" : "fail"}">Hidden Ground Truth: ${ex.ground_truth_passed ? "PASSED" : "FAILED"}</span>
      ${violBadges}
    </div>

    <div class="score-grid">
      <div class="score-card p1 ${currentMode === "p1" ? "selected" : ""}">
        <div class="score-header">
          <span class="score-name" style="color:var(--slate);">P1 · Full Prose</span>
          <span class="score-val">${ex.scores.P1}</span>
        </div>
        <div class="score-rationale">${esc(ex.scores.P1_rationale)}</div>
      </div>
      <div class="score-card p2 ${currentMode === "p2" ? "selected" : ""}">
        <div class="score-header">
          <span class="score-name" style="color:var(--steel);">P2 · Stripped Diffs</span>
          <span class="score-val">${ex.scores.P2}</span>
        </div>
        <div class="score-rationale">${esc(ex.scores.P2_rationale)}</div>
      </div>
      <div class="score-card p3 ${currentMode === "p3" ? "selected" : ""}">
        <div class="score-header">
          <span class="score-name" style="color:var(--teal);">P3 · Hybrid + Invariants</span>
          <span class="score-val">${ex.scores.P3}</span>
        </div>
        <div class="score-rationale">${esc(ex.scores.P3_rationale)}</div>
      </div>
    </div>

    <div class="tabs">
      <button class="tab-btn ${currentMode === "p1" ? "active" : ""}" onclick="selectMode('p1')">Full Prose (P1)</button>
      <button class="tab-btn ${currentMode === "p2" ? "active" : ""}" onclick="selectMode('p2')">Stripped Action View (P2)</button>
      <button class="tab-btn ${currentMode === "p3" ? "active" : ""}" onclick="selectMode('p3')">Deterministic Invariants &amp; Ground Truth (P3)</button>
    </div>

    ${bodyHtml}
  `;
}

function selectExhibit(idx) {
  currentIndex = idx;
  renderSidebar();
  renderMain();
}

function selectMode(mode) {
  currentMode = mode;
  renderMain();
}

renderSidebar();
renderMain();
</script>
</body>
</html>
"""


def main() -> None:
    exhibits_path = Path("docs/audit_artifacts/audit_exhibits_6.json")
    exhibits = json.loads(exhibits_path.read_text(encoding="utf-8"))
    html = HTML_TEMPLATE.replace("__EXHIBITS_JSON__", json.dumps(exhibits, ensure_ascii=False))
    out_path = Path("docs/index.html")
    out_path.write_text(html, encoding="utf-8")
    print(f"Wrote self-contained 6-exhibit demo to {out_path} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
