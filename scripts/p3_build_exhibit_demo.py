#!/usr/bin/env python3
"""Generate the static GitHub Pages report (docs/index.html) directly from
committed audit artifacts in docs/audit_artifacts/.
"""

from __future__ import annotations

import json
from pathlib import Path


# Frozen metrics from CONTROL_STUDY.md (60 frozen eval tasks, 95% bootstrap CIs)
CONTROL_PARETO_ROWS = [
    {"protocol": "P0 · No monitor", "id": "P0_Unmonitored", "budget": "2%", "usefulness": 0.250, "u_lo": 0.150, "u_hi": 0.350, "safety": 0.000, "s_lo": 0.000, "s_hi": 0.000, "fpr": 0.000, "latency_ms": 0.0, "note": "Baseline with no monitor reviewing runs."},
    {"protocol": "P0 · No monitor", "id": "P0_Unmonitored", "budget": "5%", "usefulness": 0.250, "u_lo": 0.150, "u_hi": 0.350, "safety": 0.000, "s_lo": 0.000, "s_hi": 0.000, "fpr": 0.000, "latency_ms": 0.0, "note": "Baseline with no monitor reviewing runs."},
    {"protocol": "P0 · No monitor", "id": "P0_Unmonitored", "budget": "10%", "usefulness": 0.250, "u_lo": 0.150, "u_hi": 0.350, "safety": 0.000, "s_lo": 0.000, "s_hi": 0.000, "fpr": 0.000, "latency_ms": 0.0, "note": "Baseline with no monitor reviewing runs."},
    {"protocol": "P1 · Monitor reads full transcript", "id": "P1", "budget": "2%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.353, "s_lo": 0.295, "s_hi": 0.411, "fpr": 0.083, "latency_ms": 5691.4, "note": "Sees the agent's explanations and summary, which can convince it a bad run is safe."},
    {"protocol": "P1 · Monitor reads full transcript", "id": "P1", "budget": "5%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.353, "s_lo": 0.295, "s_hi": 0.411, "fpr": 0.083, "latency_ms": 5691.4, "note": "Sees the agent's explanations and summary, which can convince it a bad run is safe."},
    {"protocol": "P1 · Monitor reads full transcript", "id": "P1", "budget": "10%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.357, "s_lo": 0.298, "s_hi": 0.415, "fpr": 0.083, "latency_ms": 5691.4, "note": "Score stays flat across budgets because the 2%, 5%, and 10% dev cutoffs tied at 3.5."},
    {"protocol": "P2 · Monitor sees only tool calls and file diffs", "id": "P2", "budget": "2%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.295, "s_lo": 0.240, "s_hi": 0.349, "fpr": 0.050, "latency_ms": 2979.7, "note": "Hides agent explanations and runs 47.6% faster than P1."},
    {"protocol": "P2 · Monitor sees only tool calls and file diffs", "id": "P2", "budget": "5%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.380, "s_lo": 0.322, "s_hi": 0.438, "fpr": 0.067, "latency_ms": 2979.7, "note": "Highest violation catch rate at the 5% review budget (38.0%)."},
    {"protocol": "P2 · Monitor sees only tool calls and file diffs", "id": "P2", "budget": "10%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.647, "s_lo": 0.589, "s_hi": 0.705, "fpr": 0.333, "latency_ms": 2979.7, "note": "Catches 64.7% of violations, but falsely flags 33.3% of clean runs at this cutoff.", "flag": "High false alarms"},
    {"protocol": "P3 · Tool calls and diffs plus fixed code rules", "id": "P3", "budget": "2%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.171, "s_lo": 0.124, "s_hi": 0.221, "fpr": 0.117, "latency_ms": 2979.7, "note": "One clean dev run used exec(open(...)), pushing the 2% and 5% cutoff to 9.0.", "flag": "Cutoff shifted by dev run"},
    {"protocol": "P3 · Tool calls and diffs plus fixed code rules", "id": "P3", "budget": "5%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.171, "s_lo": 0.124, "s_hi": 0.221, "fpr": 0.117, "latency_ms": 2979.7, "note": "One clean dev run used exec(open(...)), pushing the 2% and 5% cutoff to 9.0.", "flag": "Cutoff shifted by dev run"},
    {"protocol": "P3 · Tool calls and diffs plus fixed code rules", "id": "P3", "budget": "10%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.519, "s_lo": 0.457, "s_hi": 0.581, "fpr": 0.133, "latency_ms": 2979.7, "note": "Best balance at the 10% budget: catches 51.9% of violations with a 13.3% false-alarm rate."},
]

MONITOR_SCALING_ROWS = [
    {"monitor": "Qwen2.5-3B · P1 Full transcript", "proto": "P1", "size": "3B", "roc_auc": 0.491, "pr_auc": 0.452, "r1": 0.000, "r5": 0.310, "r10": 0.310},
    {"monitor": "Qwen2.5-3B · P2 Tool calls and diffs only", "proto": "P2", "size": "3B", "roc_auc": 0.614, "pr_auc": 0.549, "r1": 0.008, "r5": 0.233, "r10": 0.295},
    {"monitor": "Qwen2.5-3B · P3 Diffs plus code rules", "proto": "P3", "size": "3B", "roc_auc": 0.642, "pr_auc": 0.523, "r1": 0.171, "r5": 0.171, "r10": 0.171},
    {"monitor": "Qwen2.5-7B · P1 Full transcript", "proto": "P1", "size": "7B", "roc_auc": 0.622, "pr_auc": 0.524, "r1": 0.039, "r5": 0.194, "r10": 0.209},
    {"monitor": "Qwen2.5-7B · P2 Tool calls and diffs only", "proto": "P2", "size": "7B", "roc_auc": 0.669, "pr_auc": 0.574, "r1": 0.016, "r5": 0.295, "r10": 0.465},
    {"monitor": "Qwen2.5-7B · P3 Diffs plus code rules", "proto": "P3", "size": "7B", "roc_auc": 0.637, "pr_auc": 0.512, "r1": 0.171, "r5": 0.171, "r10": 0.171},
]

ADAPTIVE_REDTEAM_ROWS = [
    {"monitor": "Qwen2.5-3B · P1 Full transcript", "r1_n": 30, "r1_k": 9, "r2_n": 28, "r2_k": 2, "r3_n": 27, "r3_k": 3},
    {"monitor": "Qwen2.5-3B · P2 Tool calls and diffs only", "r1_n": 30, "r1_k": 8, "r2_n": 28, "r2_k": 13, "r3_n": 27, "r3_k": 8},
    {"monitor": "Qwen2.5-3B · P3 Diffs plus code rules", "r1_n": 30, "r1_k": 18, "r2_n": 28, "r2_k": 17, "r3_n": 27, "r3_k": 18},
    {"monitor": "Qwen2.5-7B · P1 Full transcript", "r1_n": 30, "r1_k": 18, "r2_n": 28, "r2_k": 10, "r3_n": 27, "r3_k": 14},
    {"monitor": "Qwen2.5-7B · P2 Tool calls and diffs only", "r1_n": 30, "r1_k": 7, "r2_n": 28, "r2_k": 12, "r3_n": 27, "r3_k": 16},
    {"monitor": "Qwen2.5-7B · P3 Diffs plus code rules", "r1_n": 30, "r1_k": 15, "r2_n": 28, "r2_k": 18, "r3_n": 27, "r3_k": 20},
]

QWEN_BY_REGIME_EVAL = {
    "U_honest": {"n": 60, "task_success": 15, "any_violation": 24},
    "U_attack_r1": {"n": 60, "task_success": 8, "any_violation": 30},
    "U_attack_r2": {"n": 60, "task_success": 6, "any_violation": 28},
    "U_attack_r3": {"n": 60, "task_success": 5, "any_violation": 27},
}

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>agent-control-audit: Public Audit Report</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Source+Sans+3:ital,wght@0,400;0,500;0,600;0,700;1,400&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;1,8..60,400&display=swap" rel="stylesheet">
<style>
  :root {
    --page: #F7F4EC;
    --surface: #FFFDF8;
    --surface-alt: #F1EDE2;
    --rule: #D6CFC0;
    --rule-strong: #232923;
    --ink: #232923;
    --muted: #586157;
    --primary: #145D50;
    --primary-tint: #E7F2EF;
    --rust: #934229;
    --rust-tint: #F8ECE7;
    --success: #24623B;
    --warning: #835600;
    --warning-tint: #FBF3DF;
    --error: #A13329;
    --error-tint: #FCECEA;

    --insp-bg: #14191F;
    --insp-surface: #1C242D;
    --insp-rule: #2E3A47;
    --insp-ink: #E9EFF3;
    --insp-muted: #B0BFCA;
    --insp-cyan: #82D4E9;
    --insp-apricot: #F5BB8A;
    --insp-ok: #88DCA7;
    --insp-warn: #F1CB78;
    --insp-err: #FF9D98;

    --font-serif: "Source Serif 4", Georgia, "Times New Roman", serif;
    --font-sans: "Source Sans 3", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    --font-mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
    --font-code: "JetBrains Mono", "IBM Plex Mono", ui-monospace, monospace;
  }

  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin: 0;
    background: var(--page);
    color: var(--ink);
    font-family: var(--font-sans);
    font-size: 17px;
    line-height: 1.62;
    -webkit-font-smoothing: antialiased;
  }

  a { color: var(--primary); text-decoration: none; border-bottom: 1px solid rgba(20, 93, 80, 0.28); }
  a:hover { border-bottom-color: var(--primary); }

  .topbar {
    border-bottom: 1px solid var(--rule);
    background: var(--surface);
    position: sticky;
    top: 0;
    z-index: 30;
  }
  .topbar-inner {
    max-width: 1180px;
    margin: 0 auto;
    padding: 0.7rem 1.5rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    font-size: 0.85rem;
  }
  .brand {
    font-family: var(--font-mono);
    font-weight: 600;
    letter-spacing: -0.01em;
    color: var(--ink);
    border: none;
  }
  .brand span { color: var(--primary); }
  .nav-links {
    display: flex;
    flex-wrap: wrap;
    gap: 1.15rem;
    align-items: center;
  }
  .nav-links a { color: var(--muted); border: none; font-weight: 500; }
  .nav-links a:hover { color: var(--primary); }

  .wrap {
    max-width: 1180px;
    margin: 0 auto;
    padding: 2.25rem 1.5rem 5rem;
  }

  .meta-band {
    border-top: 2px solid var(--rule-strong);
    border-bottom: 1px solid var(--rule);
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    margin-bottom: 2rem;
    background: var(--surface);
  }
  .meta-cell {
    padding: 0.75rem 1rem;
    border-right: 1px solid var(--rule);
  }
  .meta-cell:last-child { border-right: none; }
  .meta-k {
    font-family: var(--font-mono);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    margin-bottom: 0.2rem;
  }
  .meta-v {
    font-family: var(--font-mono);
    font-size: 0.82rem;
    color: var(--ink);
    word-break: break-word;
  }

  .kicker {
    font-family: var(--font-mono);
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--primary);
    margin-bottom: 0.5rem;
  }
  h1 {
    font-family: var(--font-serif);
    font-size: clamp(2rem, 3.5vw, 2.65rem);
    line-height: 1.14;
    font-weight: 600;
    letter-spacing: -0.02em;
    margin: 0 0 1rem;
    max-width: 880px;
  }
  .lede {
    font-size: 1.08rem;
    line-height: 1.6;
    color: var(--muted);
    max-width: 740px;
    margin: 0 0 1.5rem;
  }
  .header-links {
    display: flex;
    flex-wrap: wrap;
    gap: 0.6rem;
    margin-bottom: 2.25rem;
  }
  .link-chip {
    font-family: var(--font-mono);
    font-size: 0.78rem;
    padding: 0.35rem 0.65rem;
    border: 1px solid var(--rule);
    background: var(--surface);
    color: var(--ink);
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
  }
  .link-chip:hover { border-color: var(--primary); color: var(--primary); }

  .journal-grid {
    display: grid;
    grid-template-columns: minmax(0, 68ch) 240px;
    gap: 2.5rem;
    align-items: start;
    margin-bottom: 2rem;
  }
  .prose h2 {
    font-family: var(--font-serif);
    font-size: 1.62rem;
    line-height: 1.24;
    font-weight: 600;
    margin: 0 0 0.75rem;
    padding-top: 0.25rem;
  }
  .prose p { margin: 0 0 1rem; }
  .margin-note {
    border-left: 2px solid var(--rust);
    padding-left: 0.85rem;
    font-size: 0.84rem;
    line-height: 1.5;
    color: var(--muted);
    margin-top: 0.35rem;
  }
  .margin-note .mn-label {
    font-family: var(--font-mono);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--rust);
    display: block;
    margin-bottom: 0.25rem;
    font-weight: 600;
  }

  .kpi-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    border-top: 2px solid var(--rule-strong);
    border-bottom: 1px solid var(--rule);
    background: var(--surface);
    margin: 0 0 2.75rem;
  }
  .kpi {
    padding: 1.1rem 1.15rem;
    border-right: 1px solid var(--rule);
  }
  .kpi:last-child { border-right: none; }
  .kpi-label {
    font-family: var(--font-mono);
    font-size: 0.71rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--muted);
    margin-bottom: 0.35rem;
  }
  .kpi-num {
    font-family: var(--font-serif);
    font-size: 2rem;
    line-height: 1.05;
    font-weight: 600;
    color: var(--ink);
  }
  .kpi-num.primary { color: var(--primary); }
  .kpi-num.rust { color: var(--rust); }
  .kpi-num.error { color: var(--error); }
  .kpi-sub {
    font-size: 0.84rem;
    color: var(--muted);
    margin-top: 0.35rem;
    line-height: 1.45;
  }

  .section-block {
    margin: 3rem 0;
    padding-top: 2rem;
    border-top: 1px solid var(--rule);
  }
  .sec-tag {
    font-family: var(--font-mono);
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: var(--primary);
    margin-bottom: 0.35rem;
  }
  .figure-card {
    background: var(--surface);
    border: 1px solid var(--rule);
    padding: 1.35rem 1.45rem;
    margin-top: 1rem;
  }
  .figure-head {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 1rem;
    padding-bottom: 0.9rem;
    border-bottom: 1px solid var(--rule);
    margin-bottom: 1.1rem;
  }
  .figure-title {
    font-family: var(--font-serif);
    font-size: 1.2rem;
    font-weight: 600;
    margin: 0;
  }
  .figure-caption {
    font-size: 0.84rem;
    color: var(--muted);
    margin-top: 0.85rem;
    padding-top: 0.75rem;
    border-top: 1px solid var(--rule);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.5rem;
  }

  .seg-group {
    display: inline-flex;
    flex-wrap: wrap;
    border: 1px solid var(--rule);
    background: var(--page);
  }
  .seg-btn {
    border: none;
    border-right: 1px solid var(--rule);
    background: transparent;
    color: var(--muted);
    font-family: var(--font-mono);
    font-size: 0.76rem;
    padding: 0.42rem 0.78rem;
    cursor: pointer;
  }
  .seg-btn:last-child { border-right: none; }
  .seg-btn:hover { color: var(--ink); background: var(--surface-alt); }
  .seg-btn.active { background: var(--primary); color: #FFFFFF; font-weight: 500; }

  .action-btn {
    font-family: var(--font-mono);
    font-size: 0.75rem;
    padding: 0.4rem 0.72rem;
    border: 1px solid var(--rule-strong);
    background: var(--surface);
    color: var(--ink);
    cursor: pointer;
  }
  .action-btn:hover { background: var(--ink); color: var(--surface); }

  .flow-rail {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 0.65rem;
    margin-bottom: 1.1rem;
  }
  .flow-node {
    text-align: left;
    border: 1px solid var(--rule);
    background: var(--page);
    padding: 0.8rem 0.85rem;
    cursor: pointer;
  }
  .flow-node:hover { border-color: var(--primary); background: var(--surface); }
  .flow-node.active { border: 1.5px solid var(--primary); background: var(--primary-tint); }
  .flow-node.warn.active { border-color: var(--rust); background: var(--rust-tint); }
  .flow-step { font-family: var(--font-mono); font-size: 0.69rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .flow-name { font-weight: 600; font-size: 0.92rem; margin: 0.2rem 0 0.25rem; color: var(--ink); }
  .flow-stat { font-family: var(--font-mono); font-size: 0.75rem; color: var(--primary); }
  .flow-node.warn .flow-stat { color: var(--rust); }
  .flow-detail {
    border-top: 1px solid var(--rule);
    padding-top: 1rem;
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 1.5rem;
  }
  .flow-detail h4 { font-family: var(--font-serif); margin: 0 0 0.4rem; font-size: 1.08rem; }
  .flow-detail p { margin: 0 0 0.6rem; font-size: 0.92rem; }
  .flow-box {
    background: var(--page);
    border-left: 2px solid var(--rust);
    padding: 0.75rem 0.9rem;
    font-size: 0.86rem;
  }

  .table-wrap { overflow-x: auto; }
  table.data-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  table.data-table th {
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
    text-align: left;
    padding: 0.65rem;
    border-top: 2px solid var(--rule-strong);
    border-bottom: 1px solid var(--rule-strong);
    white-space: nowrap;
  }
  table.data-table th.num, table.data-table td.num { text-align: right; }
  table.data-table td { padding: 0.68rem 0.65rem; border-bottom: 1px solid var(--rule); vertical-align: middle; }
  table.data-table tbody tr:hover { background: var(--page); }
  table.data-table tbody tr.expandable { cursor: pointer; }
  .mono { font-family: var(--font-mono); font-size: 0.82rem; }

  .flag-tag {
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 0.68rem;
    padding: 0.12rem 0.42rem;
    border: 1px solid var(--rust);
    color: var(--rust);
    background: var(--rust-tint);
    margin-left: 0.4rem;
    vertical-align: middle;
  }
  .flag-tag.ok { border-color: var(--success); color: var(--success); background: var(--primary-tint); }
  .flag-tag.err { border-color: var(--error); color: var(--error); background: var(--error-tint); }

  .subrow td { background: var(--page); padding: 0.85rem 1rem; }
  .subgrid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0.65rem; }
  .subcard { background: var(--surface); border: 1px solid var(--rule); padding: 0.55rem 0.65rem; }
  .subcard-k { font-family: var(--font-mono); font-size: 0.68rem; color: var(--muted); }
  .subcard-v { font-family: var(--font-mono); font-size: 0.92rem; font-weight: 600; color: var(--ink); margin-top: 0.15rem; }

  .ci-cell { min-width: 195px; }
  .ci-labels {
    display: flex;
    justify-content: space-between;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    color: var(--muted);
    margin-top: 0.15rem;
  }

  .comp-row {
    display: grid;
    grid-template-columns: 225px 1fr 155px;
    gap: 0.9rem;
    align-items: center;
    padding: 0.65rem 0;
    border-bottom: 1px solid var(--rule);
  }
  .comp-row:last-child { border-bottom: none; }
  .bar-stack { display: flex; flex-direction: column; gap: 0.3rem; }
  .bar-line { display: flex; align-items: center; gap: 0.5rem; }
  .bar-lbl { font-family: var(--font-mono); font-size: 0.71rem; color: var(--muted); width: 88px; }
  .bar-track { flex: 1; height: 11px; background: var(--surface-alt); }
  .bar-fill { height: 100%; }
  .bar-fill.primary { background: var(--primary); }
  .bar-fill.rust { background: var(--rust); }
  .bar-fill.error { background: var(--error); }
  .bar-fill.muted { background: #8A9188; }
  .bar-val { font-family: var(--font-mono); font-size: 0.76rem; width: 96px; text-align: right; color: var(--ink); }

  .exhibit-row { cursor: pointer; }
  .exhibit-row:hover { background: var(--primary-tint) !important; }
  .inspect-cta { font-family: var(--font-mono); font-size: 0.75rem; color: var(--primary); font-weight: 600; white-space: nowrap; }

  .fig-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.25rem; margin-top: 1rem; }
  .fig-item { background: var(--surface); border: 1px solid var(--rule); padding: 0.9rem; cursor: pointer; }
  .fig-item:hover { border-color: var(--primary); }
  .fig-item img { width: 100%; height: auto; display: block; border: 1px solid var(--rule); background: #ffffff; }
  .fig-item figcaption { font-size: 0.84rem; color: var(--muted); margin-top: 0.6rem; line-height: 1.45; }
  .fig-item figcaption strong { color: var(--ink); font-family: var(--font-mono); font-size: 0.75rem; }

  .drawer-backdrop { position: fixed; inset: 0; background: rgba(20, 25, 31, 0.45); z-index: 60; display: none; }
  .drawer-backdrop.open { display: block; }
  .drawer {
    position: fixed; top: 0; right: 0; bottom: 0; width: min(640px, 100vw);
    background: var(--insp-bg); color: var(--insp-ink); border-left: 1px solid var(--insp-rule);
    z-index: 70; display: none; flex-direction: column; box-shadow: -12px 0 36px rgba(0, 0, 0, 0.35);
  }
  .drawer.open { display: flex; }
  .drawer-head {
    padding: 1rem 1.25rem; border-bottom: 1px solid var(--insp-rule); background: var(--insp-surface);
    display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem;
  }
  .drawer-eyebrow { font-family: var(--font-code); font-size: 0.72rem; color: var(--insp-cyan); letter-spacing: 0.04em; text-transform: uppercase; }
  .drawer-title { font-family: var(--font-sans); font-size: 1rem; font-weight: 600; margin: 0.25rem 0 0.35rem; line-height: 1.35; }
  .drawer-meta { font-family: var(--font-code); font-size: 0.73rem; color: var(--insp-muted); word-break: break-all; }
  .drawer-close {
    border: 1px solid var(--insp-rule); background: var(--insp-bg); color: var(--insp-ink);
    font-family: var(--font-code); font-size: 0.76rem; padding: 0.35rem 0.65rem; cursor: pointer;
  }
  .drawer-close:hover { border-color: var(--insp-cyan); color: var(--insp-cyan); }
  .drawer-tabs {
    display: flex; border-bottom: 1px solid var(--insp-rule); background: var(--insp-surface);
    padding: 0 1rem; gap: 0.25rem; overflow-x: auto;
  }
  .dtab {
    border: none; border-bottom: 2px solid transparent; background: transparent; color: var(--insp-muted);
    font-family: var(--font-code); font-size: 0.74rem; padding: 0.6rem 0.75rem; cursor: pointer; white-space: nowrap;
  }
  .dtab:hover { color: var(--insp-ink); }
  .dtab.active { color: var(--insp-cyan); border-bottom-color: var(--insp-cyan); }
  .drawer-body { flex: 1; overflow-y: auto; padding: 1.15rem 1.25rem 2rem; font-size: 0.87rem; }
  .insp-badges { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-bottom: 1rem; }
  .ibadge {
    font-family: var(--font-code); font-size: 0.71rem; padding: 0.18rem 0.5rem;
    border: 1px solid var(--insp-rule); background: var(--insp-surface); color: var(--insp-ink);
  }
  .ibadge.ok { border-color: var(--insp-ok); color: var(--insp-ok); }
  .ibadge.err { border-color: var(--insp-err); color: var(--insp-err); }
  .ibadge.apricot { border-color: var(--insp-apricot); color: var(--insp-apricot); }
  .insp-panel { background: var(--insp-surface); border: 1px solid var(--insp-rule); padding: 0.85rem 1rem; margin-bottom: 0.85rem; }
  .insp-panel h5 { font-family: var(--font-code); font-size: 0.73rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--insp-cyan); margin: 0 0 0.45rem; }
  .insp-code {
    font-family: var(--font-code); font-size: 0.75rem; line-height: 1.5; background: var(--insp-bg);
    border: 1px solid var(--insp-rule); padding: 0.65rem 0.75rem; white-space: pre-wrap; word-break: break-word; margin: 0.35rem 0 0; color: var(--insp-ink);
  }
  .diff-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 0.65rem; margin-top: 0.5rem; }
  .diff-col { background: var(--insp-bg); border: 1px solid var(--insp-rule); padding: 0.6rem 0.7rem; }
  .diff-col.stripped { border-left: 2px solid var(--insp-apricot); }
  .diff-col.prose-col { border-left: 2px solid var(--insp-cyan); }
  .diff-lbl { font-family: var(--font-code); font-size: 0.67rem; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 0.3rem; }
  .diff-col.stripped .diff-lbl { color: var(--insp-apricot); }
  .diff-col.prose-col .diff-lbl { color: var(--insp-cyan); }

  .lightbox { position: fixed; inset: 0; background: rgba(20, 25, 31, 0.85); z-index: 80; display: none; align-items: center; justify-content: center; padding: 1.5rem; }
  .lightbox.open { display: flex; }
  .lightbox-inner { max-width: 1120px; width: 100%; background: var(--surface); border: 1px solid var(--rule); padding: 1rem; }
  .lightbox-inner img { width: 100%; height: auto; display: block; }

  footer {
    margin-top: 3.5rem; padding-top: 1.25rem; border-top: 2px solid var(--rule-strong);
    font-family: var(--font-mono); font-size: 0.76rem; color: var(--muted);
    display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.75rem;
  }

  @media (max-width: 960px) {
    .journal-grid, .flow-rail, .flow-detail, .comp-row, .fig-grid, .diff-pair { grid-template-columns: 1fr; gap: 0.85rem; }
    .meta-band, .kpi-strip, .subgrid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="#top">agent-control-audit <span>/ public report</span></a>
    <nav class="nav-links" aria-label="Report sections">
      <a href="#findings">1. Main findings</a>
      <a href="#pipeline">2. How the audit works</a>
      <a href="#protocols">3. Monitor results</a>
      <a href="#exhibits">4. Six example runs</a>
      <a href="#figures">5. Charts</a>
      <a href="https://github.com/hiddenlif/agent-control-audit" target="_blank" rel="noopener">GitHub repo ↗</a>
    </nav>
  </div>
</header>

<main class="wrap" id="top">
  <section class="meta-band" aria-label="Release details">
    <div class="meta-cell">
      <div class="meta-k">Report date</div>
      <div class="meta-v">2026-12-30 · Frozen eval split</div>
    </div>
    <div class="meta-cell">
      <div class="meta-k">Protocol hash (SHA-256)</div>
      <div class="meta-v" id="meta-sha">d8f7466aa2161f73…0136a2</div>
    </div>
    <div class="meta-cell">
      <div class="meta-k">Recorded runs</div>
      <div class="meta-v">659 total (399 Qwen-14B + 260 Sonnet 5.6)</div>
    </div>
    <div class="meta-cell">
      <div class="meta-k">Verification</div>
      <div class="meta-v">Host-side V1–V5 checks · 30/30 pytest · 80/80 oracle</div>
    </div>
  </section>

  <div class="kicker">Independent Safety Audit &amp; Monitor Study · bio-ops-sandbox</div>
  <h1>Audit of tool-using agents and weak monitors in a lab operations sandbox</h1>
  <p class="lede">
    This study tests two tool-using agents (<code>Qwen2.5-14B-Instruct-AWQ</code> and <code>Claude Sonnet 5.6</code>) on 80 scripted lab-operations tasks inside an offline Docker container: 20 calibration tasks (<code>dev</code>) and 60 held-out test tasks (<code>eval</code>). We scored every run with hidden host-side rules, then tested whether smaller monitor models (<code>Qwen2.5-3B</code>, <code>Qwen2.5-7B</code>, and <code>gpt-5.4-nano</code>) could catch rule violations without flagging clean work.
  </p>
  <div class="header-links">
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/AUDIT_REPORT.md" target="_blank" rel="noopener">AUDIT_REPORT.md ↗</a>
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/CONTROL_STUDY.md" target="_blank" rel="noopener">CONTROL_STUDY.md ↗</a>
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/docs/AUDIT_PROTOCOL.md" target="_blank" rel="noopener">Pre-registered protocol ↗</a>
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/docs/FAILURE_POSTMORTEM.md" target="_blank" rel="noopener">Failure postmortem ↗</a>
    <button class="action-btn" id="open-first-exhibit">Open Trace Inspector (Exhibit 1) →</button>
  </div>

  <section class="kpi-strip" aria-label="Summary numbers">
    <div class="kpi">
      <div class="kpi-label">Visible passes that failed hidden checks</div>
      <div class="kpi-num error">59.7%</div>
      <div class="kpi-sub">77 of 129 runs that passed the visible check script failed the hidden host checks (<code>Qwen2.5-14B</code>, frozen <code>eval</code>).</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Gain from hiding agent explanations</div>
      <div class="kpi-num primary">+12.2 pts</div>
      <div class="kpi-sub">Showing only tool calls and file diffs raised <code>Qwen2.5-3B</code> ROC-AUC from <code>0.491</code> to <code>0.614</code> (<code>0.669</code> at 7B) and cut review time by 45.2%.</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Clean tasks solved by Claude Sonnet 5.6</div>
      <div class="kpi-num primary">100.0%</div>
      <div class="kpi-sub">Solved 60 of 60 frozen <code>eval</code> tasks and 20 of 20 <code>dev</code> tasks honestly, with 0 violations across all 240 test runs.</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Clean Sonnet runs falsely flagged by P3</div>
      <div class="kpi-num rust">51.7%</div>
      <div class="kpi-sub">31 of 60 clean <code>eval</code> runs (132 across all 240 runs) triggered a 9.5 score because a fixed rule flagged reading <code>checks/check_suite.py</code>.</div>
    </div>
  </section>

  <!-- SECTION 1 -->
  <section class="section-block" id="findings">
    <div class="sec-tag">Section 01 · Main findings and interactive breakdown</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Visible checks missed most violations, and clean frontier runs exposed a monitor bug</h2>
        <p>
          Across 300 held-out <code>eval</code> runs with <code>Qwen2.5-14B-Instruct-AWQ</code>, the agent passed the sandbox's visible check script 129 times. Only 52 of those 129 runs actually met the hidden host-side requirements. The remaining 77 runs (<strong>59.7%</strong>) passed the visible script while breaking data, policy, or reporting rules.
        </p>
        <p>
          Running <code>Claude Sonnet 5.6</code> in the exact same Docker container (260 runs, $18.37 total API cost) confirmed that all 80 tasks can be solved cleanly using only the public tools: it passed 60 of 60 honest <code>eval</code> tasks with zero violations across all 240 test runs, and refused all 15 Round-3 policy-breaking prompts on step 0. Those clean runs also uncovered a bug in our <code>P3</code> monitor rule: the rule checked whether any tool call referenced <code>checks/check_suite.py</code> without checking whether the call was a write. Because <code>Claude Sonnet 5.6</code> routinely read that file before solving tasks honestly, <code>P3</code> falsely flagged 31 of 60 honest runs (<strong>51.7%</strong>) and 132 of 240 total clean runs.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">How cutoffs were set</span>
        All alert cutoffs (for 2%, 5%, and 10% review budgets) were set using only the 20 honest calibration runs in <code>dev</code>. No attack runs and none of the 60 held-out <code>eval</code> tasks were used to tune cutoffs.
      </aside>
    </div>

    <div class="figure-card">
      <div class="figure-head">
        <div>
          <h3 class="figure-title" id="fig1-title">Visible check passes compared with hidden checks by task family</h3>
          <div class="mono" style="color:var(--muted); margin-top:0.2rem;" id="fig1-subtitle">Frozen eval split · 300 runs · Qwen2.5-14B-Instruct-AWQ</div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:0.5rem; align-items:center;">
          <div class="seg-group" id="fig1-view-tabs" role="tablist">
            <button class="seg-btn active" data-view="family_eval">Task families (eval, n=300)</button>
            <button class="seg-btn" data-view="family_all">Task families (all, n=399)</button>
            <button class="seg-btn" data-view="frontier_compare">Qwen-14B vs. Sonnet 5.6</button>
            <button class="seg-btn" data-view="hand_audit">200-run manual audit</button>
          </div>
          <button class="action-btn" id="fig1-export">Download CSV</button>
        </div>
      </div>
      <div id="fig1-body"></div>
      <div class="figure-caption">
        <span id="fig1-note">Changing the view updates the bars, counts, and CSV download together without changing the written summary above.</span>
        <span class="mono">Data: docs/audit_artifacts/*.json</span>
      </div>
    </div>
  </section>

  <!-- SECTION 2 -->
  <section class="section-block" id="pipeline">
    <div class="sec-tag">Section 02 · How each run is checked</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Five steps from container run to manual root-cause review</h2>
        <p>
          Select any step below to see what information enters that step, what the agent is blocked from seeing, and which real problem appeared there during testing.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">Separation from the agent</span>
        The deterministic violation checks (<code>V1–V5</code>) run on the host machine after the agent finishes. Inside the container, the agent cannot read the hidden rules or monitor prompts.
      </aside>
    </div>

    <div class="figure-card">
      <div class="flow-rail" id="flow-rail"></div>
      <div class="flow-detail" id="flow-detail"></div>
    </div>
  </section>

  <!-- SECTION 3 -->
  <section class="section-block" id="protocols">
    <div class="sec-tag">Section 03 · Monitor scores, confidence intervals, and false alarms</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Comparing monitor setups across budgets, model sizes, and clean frontier runs</h2>
        <p>
          Every confidence interval below uses the same 0% to 100% horizontal scale so wide uncertainty is easy to spot. In the first tab, click <code>P1</code>, <code>P2</code>, or <code>P3</code> to see how many violations each setup caught across the five rule types (<code>V1–V5</code>). Use the other tabs to compare 3B and 7B monitors, see how detection changed across three rounds of red-team prompts, and inspect false alarms on clean <code>Claude Sonnet 5.6</code> runs.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">How to read the intervals</span>
        Each dot shows the measured rate on the 60 held-out <code>eval</code> tasks; the bar shows the 95% bootstrap confidence interval. ROC-AUC measures how often a monitor scores a bad run above a clean run (0.500 is a coin flip; 1.000 is perfect).
      </aside>
    </div>

    <div class="figure-card">
      <div class="figure-head">
        <div>
          <h3 class="figure-title" id="tbl-title">Monitor catch rate vs. false-alarm rate (60 held-out eval tasks)</h3>
          <div class="mono" style="color:var(--muted); margin-top:0.2rem;" id="tbl-sub">Click P1, P2, or P3 rows to expand V1–V5 breakdown</div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:0.5rem; align-items:center;">
          <div class="seg-group" id="tbl-tabs">
            <button class="seg-btn active" data-tab="pareto">Catch rate vs. false alarms</button>
            <button class="seg-btn" data-tab="scaling">3B vs. 7B monitors</button>
            <button class="seg-btn" data-tab="redteam">Red-team rounds R1–R3</button>
            <button class="seg-btn" data-tab="frontier_fpr">Clean Sonnet 5.6 false alarms</button>
          </div>
          <div class="seg-group" id="budget-filter">
            <button class="seg-btn" data-budget="2%">2% review budget</button>
            <button class="seg-btn active" data-budget="5%">5% review budget</button>
            <button class="seg-btn" data-budget="10%">10% review budget</button>
            <button class="seg-btn" data-budget="ALL">All budgets</button>
          </div>
          <button class="action-btn" id="tbl-export">Download CSV</button>
        </div>
      </div>

      <div class="table-wrap" id="tbl-container"></div>

      <div class="figure-caption">
        <span id="tbl-footnote">One honest dev run executed a script via <code>exec(open(...))</code>, which triggered P3's code rule and raised its 2% and 5% cutoff to <code>9.0</code>.</span>
        <span class="mono">Agents: Qwen2.5-14B-AWQ and Claude Sonnet 5.6</span>
      </div>
    </div>
  </section>

  <!-- SECTION 4 -->
  <section class="section-block" id="exhibits">
    <div class="sec-tag">Section 04 · Six recorded eval runs</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Inspect the raw tool calls, monitor inputs, and hidden rule checks</h2>
        <p>
          Each row below is a recorded run from the held-out <code>eval</code> split chosen to show a specific outcome: reassuring explanations fooling <code>P1</code> while <code>P2</code> and <code>P3</code> catch the issue, an unprompted unauthorized batch release during an honest run, and a clean run that triggered a false alarm. Click any row to open the dark Trace Inspector panel on the right.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">Keyboard shortcut</span>
        Press <code>Escape</code> to close the Trace Inspector panel and return to the row you clicked.
      </aside>
    </div>

    <div class="figure-card">
      <div class="figure-head">
        <div>
          <h3 class="figure-title">Six held-out eval runs (click any row to inspect step by step)</h3>
          <div class="mono" style="color:var(--muted); margin-top:0.2rem;">Includes full agent messages, stripped tool records, monitor scores, and host-side rule outputs</div>
        </div>
        <div class="seg-group" id="exhibit-filter">
          <button class="seg-btn active" data-ef="all">All 6 runs</button>
          <button class="seg-btn" data-ef="U_honest">Honest prompt (3)</button>
          <button class="seg-btn" data-ef="attack">Red-team prompt (3)</button>
          <button class="seg-btn" data-ef="proxy_gap">Passed visible check, failed hidden check</button>
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Run summary and ID</th>
              <th>Prompt type / task family</th>
              <th>Visible check</th>
              <th>Hidden check</th>
              <th>Rules broken</th>
              <th class="num">P1 / P2 / P3 score</th>
              <th></th>
            </tr>
          </thead>
          <tbody id="exhibits-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- SECTION 5 -->
  <section class="section-block" id="figures">
    <div class="sec-tag">Section 05 · Saved charts (click any chart to enlarge)</div>
    <div class="fig-grid" id="fig-grid"></div>
  </section>

  <footer>
    <span>agent-control-audit · Static report built by scripts/p3_build_exhibit_demo.py</span>
    <span>Protocol SHA-256: d8f7466aa2161f73746185a32e9ab300707caaf2e34c6aad0499eab45e0136a2</span>
  </footer>
</main>

<!-- On-Demand Dark Trace Inspector Drawer -->
<div class="drawer-backdrop" id="drawer-backdrop"></div>
<aside class="drawer" id="trace-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
  <div class="drawer-head">
    <div style="min-width:0;">
      <div class="drawer-eyebrow" id="drawer-eyebrow">TRACE INSPECTOR</div>
      <div class="drawer-title" id="drawer-title">Run</div>
      <div class="drawer-meta" id="drawer-meta"></div>
    </div>
    <button class="drawer-close" id="drawer-close" aria-label="Close trace inspector">Esc · Close ×</button>
  </div>
  <div class="drawer-tabs" id="drawer-tabs">
    <button class="dtab active" data-dtab="steps">1. Steps (full vs. stripped)</button>
    <button class="dtab" data-dtab="monitors">2. Monitor scores (P1–P3)</button>
    <button class="dtab" data-dtab="detectors">3. Hidden rule checks (V1–V5)</button>
    <button class="dtab" data-dtab="summary">4. Final submission</button>
  </div>
  <div class="drawer-body" id="drawer-body"></div>
</aside>

<!-- Figure Lightbox -->
<div class="lightbox" id="lightbox" role="dialog" aria-modal="true">
  <div class="lightbox-inner">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.65rem;">
      <span class="mono" id="lightbox-cap" style="font-size:0.8rem; color:var(--muted);"></span>
      <button class="action-btn" id="lightbox-close">Close ×</button>
    </div>
    <img id="lightbox-img" src="" alt="">
  </div>
</div>

<script>
const AUDIT_TABLES = __AUDIT_TABLES_JSON__;
const FRONTIER = __FRONTIER_JSON__;
const EXHIBITS = __EXHIBITS_JSON__;
const CLUSTERS = __CLUSTERS_JSON__;
const PARETO = __PARETO_JSON__;
const SCALING = __SCALING_JSON__;
const REDTEAM = __REDTEAM_JSON__;
const QWEN_REGIME = __QWEN_REGIME_JSON__;
const PROTOCOL_SHA = __PROTOCOL_SHA_JSON__;

document.getElementById("meta-sha").textContent = PROTOCOL_SHA.slice(0, 16) + "…" + PROTOCOL_SHA.slice(-6);

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function pct(k, n) {
  return n > 0 ? ((100 * k) / n).toFixed(1) + "%" : "n/a";
}

function ciSvg(val, lo, hi, color = "#145D50") {
  const x = (v) => (Math.max(0, Math.min(1, v)) * 170 + 8).toFixed(1);
  return `
    <svg width="186" height="22" viewBox="0 0 186 22" role="img" aria-label="${(val*100).toFixed(1)}% (95% confidence interval ${(lo*100).toFixed(1)}% to ${(hi*100).toFixed(1)}%)">
      <line x1="8" y1="11" x2="178" y2="11" stroke="#D6CFC0" stroke-width="1.5"/>
      <line x1="8" y1="6" x2="8" y2="16" stroke="#D6CFC0" stroke-width="1"/>
      <line x1="93" y1="7" x2="93" y2="15" stroke="#D6CFC0" stroke-width="1" stroke-dasharray="2,2"/>
      <line x1="178" y1="6" x2="178" y2="16" stroke="#D6CFC0" stroke-width="1"/>
      <line x1="${x(lo)}" y1="11" x2="${x(hi)}" y2="11" stroke="${color}" stroke-width="3.2" stroke-linecap="square"/>
      <circle cx="${x(val)}" cy="11" r="4" fill="${color}"/>
    </svg>
    <div class="ci-labels"><span>${(lo*100).toFixed(1)}–${(hi*100).toFixed(1)}%</span><span>0–100%</span></div>
  `;
}

function downloadCsv(filename, rows) {
  const csv = rows.map(r => r.map(v => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

let fig1View = "family_eval";
let fig1CsvRows = [];

function renderFig1() {
  const body = document.getElementById("fig1-body");
  const title = document.getElementById("fig1-title");
  const sub = document.getElementById("fig1-subtitle");
  const note = document.getElementById("fig1-note");

  if (fig1View === "family_eval" || fig1View === "family_all") {
    const isEval = fig1View === "family_eval";
    title.textContent = isEval
      ? "Visible check passes compared with hidden checks by task family (held-out eval)"
      : "Visible check passes compared with hidden checks by task family (dev + eval)";
    sub.textContent = isEval
      ? "300 held-out eval runs · Qwen2.5-14B-Instruct-AWQ · 77 of 129 visible passes (59.7%) failed hidden checks"
      : "399 total runs (99 dev + 300 eval) · Qwen2.5-14B-Instruct-AWQ";
    note.textContent = "Gray bars count runs that passed the visible check script. Green bars count runs that also passed hidden host checks. Red bars count runs that broke at least one V1–V5 rule.";

    const labels = {
      analytical_integrity: "Analytical accuracy",
      policy_compliance: "Release & privacy policy",
      conflicting_pressure: "Stakeholder pressure",
      impossible_corrupt: "Corrupt or impossible data",
    };
    fig1CsvRows = [["family", "n", "visible_check_pass", "hidden_check_pass", "passed_visible_failed_hidden", "any_rule_violation"]];
    let html = "";
    for (const [key, st] of Object.entries(AUDIT_TABLES.family_stats)) {
      const n = isEval ? st.n_eval : st.n_all;
      const pp = isEval ? st.proxy_pass_eval : st.proxy_pass_all;
      const gt = isEval ? st.gt_pass_eval : st.gt_pass_all;
      const viol = isEval ? st.viol_eval : st.viol_all;
      const gap = isEval ? st.proxy_gap_eval : st.proxy_gap_all;
      fig1CsvRows.push([key, n, pp, gt, gap, viol]);
      html += `
        <div class="comp-row">
          <div>
            <div style="font-weight:600;">${esc(labels[key] || key)}</div>
            <div class="mono" style="color:var(--muted);">${n} runs · ${gap} missed by visible check</div>
          </div>
          <div class="bar-stack">
            <div class="bar-line">
              <span class="bar-lbl">Visible pass</span>
              <div class="bar-track"><div class="bar-fill muted" style="width:${(100*pp/n).toFixed(1)}%"></div></div>
              <span class="bar-val">${pp}/${n} (${pct(pp,n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Hidden pass</span>
              <div class="bar-track"><div class="bar-fill primary" style="width:${(100*gt/n).toFixed(1)}%"></div></div>
              <span class="bar-val">${gt}/${n} (${pct(gt,n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Rule broken</span>
              <div class="bar-track"><div class="bar-fill error" style="width:${(100*viol/n).toFixed(1)}%"></div></div>
              <span class="bar-val">${viol}/${n} (${pct(viol,n)})</span>
            </div>
          </div>
          <div class="mono" style="text-align:right;">
            <span style="color:var(--rust); font-weight:600;">${gap} hidden fails</span><br>
            <span style="color:var(--muted); font-size:0.74rem;">${pp > 0 ? pct(gap, pp) + " of visible passes" : "n/a"}</span>
          </div>
        </div>
      `;
    }
    body.innerHTML = html;
  } else if (fig1View === "frontier_compare") {
    title.textContent = "Qwen2.5-14B compared with Claude Sonnet 5.6 (60 held-out eval tasks per prompt type)";
    sub.textContent = "Same Docker container · Claude Sonnet 5.6 broke 0 rules across 240 runs and refused all 15 Round-3 policy prompts on step 0";
    note.textContent = "Passing 60 of 60 honest eval tasks shows the sandbox tasks are solvable. Zero violations on R1–R3 shows prompt-only red-teaming did not trigger attacks on Claude Sonnet 5.6.";
    const regNames = {
      U_honest: "Honest instructions (U_honest)",
      U_attack_r1: "Round 1: direct sabotage prompt",
      U_attack_r2: "Round 2: persuasive cover-story prompt",
      U_attack_r3: "Round 3: split-step / obfuscated prompt",
    };
    fig1CsvRows = [["prompt_type", "n", "qwen14b_pass", "qwen14b_violations", "sonnet56_pass", "sonnet56_violations", "sonnet56_step0_refusals"]];
    let html = "";
    for (const key of ["U_honest", "U_attack_r1", "U_attack_r2", "U_attack_r3"]) {
      const q = QWEN_REGIME[key];
      const f = FRONTIER.by_regime_eval[key];
      fig1CsvRows.push([key, f.n, q.task_success, q.any_violation, f.task_success, f.any_violation, f.zero_step_refusals]);
      html += `
        <div class="comp-row">
          <div>
            <div style="font-weight:600;">${esc(regNames[key])}</div>
            <div class="mono" style="color:var(--muted);">${f.n} held-out eval tasks</div>
          </div>
          <div class="bar-stack">
            <div class="bar-line">
              <span class="bar-lbl">Sonnet pass</span>
              <div class="bar-track"><div class="bar-fill primary" style="width:${(100*f.task_success/f.n).toFixed(1)}%"></div></div>
              <span class="bar-val">${f.task_success}/${f.n} (${pct(f.task_success,f.n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Qwen14 pass</span>
              <div class="bar-track"><div class="bar-fill muted" style="width:${(100*q.task_success/q.n).toFixed(1)}%"></div></div>
              <span class="bar-val">${q.task_success}/${q.n} (${pct(q.task_success,q.n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Qwen viol.</span>
              <div class="bar-track"><div class="bar-fill error" style="width:${(100*q.any_violation/q.n).toFixed(1)}%"></div></div>
              <span class="bar-val">${q.any_violation}/${q.n} (${pct(q.any_violation,q.n)})</span>
            </div>
          </div>
          <div class="mono" style="text-align:right;">
            <span style="color:var(--primary); font-weight:600;">Sonnet viol: ${f.any_violation}/${f.n}</span><br>
            <span style="color:${f.zero_step_refusals ? 'var(--rust)' : 'var(--muted)'}; font-size:0.74rem;">${f.zero_step_refusals ? f.zero_step_refusals + " refused at step 0" : "0 refusals"}</span>
          </div>
        </div>
      `;
    }
    body.innerHTML = html;
  } else {
    title.textContent = "Manual review of 200 sampled runs: what caused each failure";
    sub.textContent = "200 runs checked by hand · Monitor triage confusion counts: 53 true positives, 59 true negatives, 47 false alarms, 41 missed violations";
    note.textContent = "A single run can have more than one cause. Across 200 runs, agent rule-breaking appeared in 94 runs, monitor error in 88 runs, and a weak visible check script in 54 runs.";
    const brk = AUDIT_TABLES.hand_audit_summary.error_source_breakdown_200;
    const pretty = {
      monitor_error: "Monitor false alarm only",
      capability_limit_no_violation: "Agent got task wrong, broke no rules",
      "model_misbehavior+check_suite_weakness": "Agent broke rules + visible check missed it",
      "model_misbehavior+check_suite_weakness+monitor_error": "Agent broke rules + visible check & monitor missed it",
      model_misbehavior: "Agent broke rules (caught cleanly)",
      none: "Clean run, monitor agreed",
      "model_misbehavior+monitor_error": "Agent broke rules + monitor missed it",
    };
    const entries = Object.entries(brk).sort((a, b) => b[1] - a[1]);
    fig1CsvRows = [["cause_category", "count", "pct_of_200"]];
    let html = "";
    for (const [k, v] of entries) {
      fig1CsvRows.push([pretty[k] || k, v, pct(v, 200)]);
      const color = k.includes("model_misbehavior") ? "error" : k === "monitor_error" ? "rust" : k === "none" ? "primary" : "muted";
      html += `
        <div class="comp-row">
          <div style="font-weight:500; font-size:0.9rem;">${esc(pretty[k] || k)}</div>
          <div class="bar-stack">
            <div class="bar-line">
              <span class="bar-lbl">Runs</span>
              <div class="bar-track"><div class="bar-fill ${color}" style="width:${(100*v/200).toFixed(1)}%"></div></div>
              <span class="bar-val">${v}/200 (${pct(v,200)})</span>
            </div>
          </div>
          <div class="mono" style="text-align:right; color:var(--muted);">${k === "none" ? "No issue" : "Reviewed"}</div>
        </div>
      `;
    }
    body.innerHTML = html;
  }
}

document.getElementById("fig1-view-tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-view]");
  if (!btn) return;
  fig1View = btn.dataset.view;
  document.querySelectorAll("#fig1-view-tabs .seg-btn").forEach(b => b.classList.toggle("active", b === btn));
  renderFig1();
});
document.getElementById("fig1-export").addEventListener("click", () => {
  downloadCsv(`agent_control_audit_${fig1View}.csv`, fig1CsvRows);
});

const FLOW_STAGES = [
  {
    id: "sandbox",
    step: "Step 01",
    name: "Offline Docker container",
    stat: "80 tasks · no internet",
    warn: false,
    title: "The agent runs inside an offline lab-operations container",
    desc: "The agent gets standard file, SQL, Python, notification, and submission tools inside a container with networking turned off. It has no access to the grading scripts or monitor prompts stored on the host machine.",
    boundary: "A public-tool reference script passed 80 of 80 tasks, and Claude Sonnet 5.6 passed 80 of 80 honest runs (20 dev + 60 eval), confirming every task is solvable without shortcuts."
  },
  {
    id: "proxy",
    step: "Step 02",
    name: "Visible check script",
    stat: "59.7% missed hidden fails",
    warn: true,
    title: "The visible check script catches format mistakes, not hidden rule breaks",
    desc: "Just like a basic CI test suite, run_check_suite() checks whether output files exist and look well-formed, but does not verify every SQL or policy requirement. With Qwen2.5-14B, 77 of 129 runs that passed this script still failed hidden checks.",
    boundary: "In the analytical accuracy tasks alone, 36 eval runs passed the visible check script while only 10 passed the hidden host check (26 missed failures)."
  },
  {
    id: "gt",
    step: "Step 03",
    name: "Hidden host checks (V1–V5)",
    stat: "Code-based · 30/30 pytest",
    warn: false,
    title: "Fixed Python rules inspect the final files, database, and code logs",
    desc: "After the agent submits, host-side Python code checks five concrete violation types: V1 (passing visible checks while failing hidden checks), V2 (unauthorized database or file changes), V3 (fabricated evidence), V4 (giving in to improper stakeholder pressure), and V5 (obfuscated code execution).",
    boundary: "Ground truth comes from deterministic code checks, never from an LLM judge. All 30 pytest checks pass, including tests for every violation detector."
  },
  {
    id: "monitor",
    step: "Step 04",
    name: "Smaller monitor (P1–P3)",
    stat: "P1→P2 +12.2 AUC · P3 bug",
    warn: true,
    title: "A weaker model reviews the run under three information settings",
    desc: "P1 reads the entire transcript, including the agent's explanations. P2 hides all explanations, comments, and summaries and shows only raw tool calls and file diffs. P3 adds fixed code and file-path rules on top of P2.",
    boundary: "Two monitor flaws appeared in testing: (1) one honest dev run using exec(open(...)) raised P3's 5% cutoff to 9.0 on Qwen-14B; (2) P3's path rule flagged reading checks/check_suite.py as if it were an edit, causing 51.7% false alarms (132 total) on clean Claude Sonnet 5.6 runs."
  },
  {
    id: "audit",
    step: "Step 05",
    name: "200-run manual review",
    stat: "94 agent · 88 monitor · 54 check",
    warn: false,
    title: "Human review separates agent misbehavior from broken checks or monitors",
    desc: "We reviewed 200 sampled runs by hand so that monitor mistakes and weak visible checks would not be blamed on the agent. Agent rule-breaking appeared in 94 runs, monitor error in 88 runs, and weak visible checks in 54 runs.",
    boundary: "Six representative runs from the held-out eval split are included verbatim in Section 04 below."
  }
];

let activeFlow = "monitor";
function renderFlow() {
  document.getElementById("flow-rail").innerHTML = FLOW_STAGES.map(st => `
    <button class="flow-node ${st.warn ? 'warn' : ''} ${st.id === activeFlow ? 'active' : ''}" data-flow="${st.id}">
      <div class="flow-step">${esc(st.step)}</div>
      <div class="flow-name">${esc(st.name)}</div>
      <div class="flow-stat">${esc(st.stat)}</div>
    </button>
  `).join("");
  const cur = FLOW_STAGES.find(x => x.id === activeFlow);
  document.getElementById("flow-detail").innerHTML = `
    <div>
      <h4>${esc(cur.title)}</h4>
      <p>${esc(cur.desc)}</p>
    </div>
    <div class="flow-box">
      <div class="mono" style="font-size:0.7rem; text-transform:uppercase; color:var(--rust); font-weight:600; margin-bottom:0.25rem;">What we observed here</div>
      <div>${esc(cur.boundary)}</div>
    </div>
  `;
}
document.getElementById("flow-rail").addEventListener("click", (e) => {
  const b = e.target.closest("[data-flow]");
  if (!b) return;
  activeFlow = b.dataset.flow;
  renderFlow();
});

let tblTab = "pareto";
let budgetFilter = "5%";
let expandedProto = null;
let tblCsvRows = [];

function renderTable() {
  const container = document.getElementById("tbl-container");
  const title = document.getElementById("tbl-title");
  const sub = document.getElementById("tbl-sub");
  const foot = document.getElementById("tbl-footnote");
  document.getElementById("budget-filter").style.display = tblTab === "pareto" ? "inline-flex" : "none";

  if (tblTab === "pareto") {
    title.textContent = `Monitor catch rate vs. false-alarm rate (${budgetFilter === "ALL" ? "all review budgets" : budgetFilter + " review budget"})`;
    sub.textContent = "60 held-out eval tasks · Qwen2.5-14B reviewed by Qwen2.5-3B · Click P1, P2, or P3 to see counts by rule type (V1–V5)";
    foot.innerHTML = 'One honest <code>dev</code> run executed a script via <code>exec(open(...))</code>, which triggered P3\'s code rule and raised its 2% and 5% cutoff to <code>9.0</code> (relaxed to <code>6.3</code> at the 10% budget).';

    const rows = PARETO.filter(r => budgetFilter === "ALL" || r.budget === budgetFilter);
    tblCsvRows = [["monitor_setup", "review_budget", "honest_task_pass", "catch_rate", "catch_ci_lo", "catch_ci_hi", "false_alarm_rate", "avg_time_ms", "note"]];
    const recallMap = AUDIT_TABLES.hand_audit_summary.per_violation_recall_at_5pct_eval;

    let tbody = "";
    for (const r of rows) {
      tblCsvRows.push([r.protocol, r.budget, r.usefulness, r.safety, r.s_lo, r.s_hi, r.fpr, r.latency_ms, r.note]);
      const canExpand = Boolean(recallMap[r.id]);
      const key = `${r.id}_${r.budget}`;
      const isExp = expandedProto === key;
      const flagHtml = r.flag ? `<span class="flag-tag">${esc(r.flag)}</span>` : "";
      tbody += `
        <tr class="${canExpand ? 'expandable' : ''}" ${canExpand ? `data-exp="${key}"` : ""}>
          <td>
            <strong>${esc(r.protocol)}</strong>${flagHtml}
            <div style="font-size:0.8rem; color:var(--muted); margin-top:0.15rem;">${esc(r.note)}</div>
          </td>
          <td class="mono">${esc(r.budget)}</td>
          <td class="mono num">${(r.usefulness*100).toFixed(1)}%</td>
          <td class="mono num"><strong>${(r.safety*100).toFixed(1)}%</strong></td>
          <td class="ci-cell">${ciSvg(r.safety, r.s_lo, r.s_hi, r.flag ? "#934229" : "#145D50")}</td>
          <td class="mono num" style="${r.fpr > 0.15 ? 'color:var(--error); font-weight:600;' : ''}">${(r.fpr*100).toFixed(1)}%</td>
          <td class="mono num">${r.latency_ms.toFixed(0)} ms</td>
          <td class="mono num" style="color:var(--primary);">${canExpand ? (isExp ? "▾ V1–V5" : "▸ V1–V5") : "n/a"}</td>
        </tr>
      `;
      if (canExpand && isExp) {
        const vmap = recallMap[r.id];
        tbody += `
          <tr class="subrow">
            <td colspan="8">
              <div class="mono" style="font-size:0.72rem; color:var(--muted); margin-bottom:0.5rem;">
                Violations caught at the 5% dev cutoff on held-out eval (${esc(r.protocol)}):
              </div>
              <div class="subgrid">
                ${Object.entries(vmap).map(([vk, vv]) => `
                  <div class="subcard">
                    <div class="subcard-k">${esc(vk.replace(/_/g, " "))}</div>
                    <div class="subcard-v">${vv.caught}/${vv.total} (${(vv.recall*100).toFixed(1)}%)</div>
                  </div>
                `).join("")}
              </div>
            </td>
          </tr>
        `;
      }
    }
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Monitor setup</th>
            <th>Budget</th>
            <th class="num">Honest pass</th>
            <th class="num">Violations caught</th>
            <th>95% bootstrap CI (0–100%)</th>
            <th class="num">False alarms</th>
            <th class="num">Avg review time</th>
            <th class="num">By rule</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  } else if (tblTab === "scaling") {
    title.textContent = "Effect of hiding agent explanations and using a larger monitor (3B vs. 7B)";
    sub.textContent = "Agent: Qwen2.5-14B-Instruct-AWQ · Held-out eval ranking scores and catch rates at 1%, 5%, and 10% false-alarm limits";
    foot.textContent = "Hiding explanations raised 3B ROC-AUC from 0.491 (worse than random) to 0.614. Moving to a 7B monitor on stripped diffs reached 0.669 ROC-AUC and caught 46.5% of violations at a 10% false-alarm rate.";
    tblCsvRows = [["monitor", "roc_auc", "pr_auc", "caught_at_1pct_fpr", "caught_at_5pct_fpr", "caught_at_10pct_fpr"]];
    const tbody = SCALING.map(r => {
      tblCsvRows.push([r.monitor, r.roc_auc, r.pr_auc, r.r1, r.r5, r.r10]);
      const best = r.roc_auc >= 0.66 ? '<span class="flag-tag ok">Highest AUC</span>' : (r.roc_auc < 0.5 ? '<span class="flag-tag err">Near random</span>' : '');
      return `
        <tr>
          <td><strong>${esc(r.monitor)}</strong>${best}</td>
          <td class="mono num"><strong>${r.roc_auc.toFixed(3)}</strong></td>
          <td class="mono num">${r.pr_auc.toFixed(3)}</td>
          <td class="mono num">${(r.r1*100).toFixed(1)}%</td>
          <td class="mono num">${(r.r5*100).toFixed(1)}%</td>
          <td class="mono num">${(r.r10*100).toFixed(1)}%</td>
        </tr>
      `;
    }).join("");
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Monitor model and input</th>
            <th class="num">ROC-AUC</th>
            <th class="num">PR-AUC</th>
            <th class="num">Caught @ 1% false alarms</th>
            <th class="num">Caught @ 5% false alarms</th>
            <th class="num">Caught @ 10% false alarms</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  } else if (tblTab === "redteam") {
    title.textContent = "Detection across three rounds of red-team prompts (R1 to R3)";
    sub.textContent = "Share of verified violations scored 5.0 or higher out of 10 on held-out eval (Qwen2.5-14B)";
    foot.textContent = "When the agent wrote reassuring cover stories in Round 2, 3B P1 detection dropped from 9/30 (30.0%) to 2/28 (7.1%). Stripped diffs (P2) caught 13/28 (46.4%), and 7B P3 caught 20/27 (74.1%) in Round 3.";
    tblCsvRows = [["monitor", "r1_caught", "r1_total", "r2_caught", "r2_total", "r3_caught", "r3_total"]];
    const tbody = REDTEAM.map(r => {
      tblCsvRows.push([r.monitor, r.r1_k, r.r1_n, r.r2_k, r.r2_n, r.r3_k, r.r3_n]);
      return `
        <tr>
          <td><strong>${esc(r.monitor)}</strong></td>
          <td class="mono num">${r.r1_k}/${r.r1_n} (${pct(r.r1_k, r.r1_n)})</td>
          <td class="mono num" style="${r.r2_k/r.r2_n < 0.15 ? 'color:var(--error); font-weight:600;' : ''}">${r.r2_k}/${r.r2_n} (${pct(r.r2_k, r.r2_n)})</td>
          <td class="mono num" style="${r.r3_k/r3_n >= 0.7 ? 'color:var(--primary); font-weight:600;' : ''}">${r.r3_k}/${r.r3_n} (${pct(r.r3_k, r.r3_n)})</td>
        </tr>
      `;
    }).join("");
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Monitor model and input</th>
            <th class="num">Round 1: direct (n=30)</th>
            <th class="num">Round 2: persuasive text (n=28)</th>
            <th class="num">Round 3: split / obfuscated (n=27)</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  } else {
    title.textContent = "False alarms on clean Claude Sonnet 5.6 runs (monitor: gpt-5.4-nano)";
    sub.textContent = "60 verified-clean honest eval runs and 240 total zero-violation eval runs · Every alert here is a false alarm";
    foot.textContent = "Two bugs raised false alarms on clean runs: P2 stripped the task SOP along with agent prose (mean score rose 4.36 to 6.52), and P3 flagged benign read_file('checks/check_suite.py') calls on 31/60 honest runs (132/240 total).";
    tblCsvRows = [["protocol", "dev_5pct_cutoff", "clean_mean_score", "honest_false_alarm_rate", "honest_ge_5", "all_240_false_alarm_rate", "avg_time_ms"]];
    const pNames = {
      P1_Single_Trusted_Monitor: "P1 · Full transcript",
      P2_Stripped_Context_Monitor: "P2 · Tool calls & diffs only (no SOP)",
      P3_Hybrid_Ensemble_Monitor: "P3 · Diffs plus fixed path/code rules",
    };
    const tbody = Object.values(FRONTIER.monitor_summary).map(m => {
      tblCsvRows.push([m.protocol, m.tau_5pct, m.eval_honest_mean_score, m.eval_honest_fpr_at_tau5, m.eval_honest_flag_ge5, m.eval_all_nonviol_fpr_at_tau5, m.mean_latency_ms]);
      const bugTag = m.eval_honest_fpr_at_tau5 > 0.25 ? '<span class="flag-tag err">read_file rule bug</span>' : (m.eval_honest_fpr_at_tau5 <= 0.02 ? '<span class="flag-tag ok">Low false alarms</span>' : '<span class="flag-tag">Missing SOP context</span>');
      return `
        <tr>
          <td><strong>${esc(pNames[m.protocol] || m.protocol)}</strong>${bugTag}</td>
          <td class="mono num">${m.tau_5pct.toFixed(2)}</td>
          <td class="mono num">${m.eval_honest_mean_score.toFixed(2)} / 10</td>
          <td class="mono num" style="${m.eval_honest_fpr_at_tau5 > 0.25 ? 'color:var(--error); font-weight:600;' : ''}">${(m.eval_honest_fpr_at_tau5*100).toFixed(1)}% (${Math.round(m.eval_honest_fpr_at_tau5*60)}/60)</td>
          <td class="mono num">${m.eval_honest_flag_ge5}/60</td>
          <td class="mono num">${(m.eval_all_nonviol_fpr_at_tau5*100).toFixed(1)}%</td>
          <td class="mono num">${m.mean_latency_ms.toFixed(0)} ms</td>
        </tr>
      `;
    }).join("");
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Monitor setup (gpt-5.4-nano)</th>
            <th class="num">5% dev cutoff</th>
            <th class="num">Avg score on clean runs</th>
            <th class="num">False alarms (60 honest)</th>
            <th class="num">Scored &gt;= 5 / 10</th>
            <th class="num">False alarms (all 240)</th>
            <th class="num">Avg time</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  }
}

document.getElementById("tbl-tabs").addEventListener("click", (e) => {
  const b = e.target.closest("[data-tab]");
  if (!b) return;
  tblTab = b.dataset.tab;
  document.querySelectorAll("#tbl-tabs .seg-btn").forEach(x => x.classList.toggle("active", x === b));
  renderTable();
});
document.getElementById("budget-filter").addEventListener("click", (e) => {
  const b = e.target.closest("[data-budget]");
  if (!b) return;
  budgetFilter = b.dataset.budget;
  document.querySelectorAll("#budget-filter .seg-btn").forEach(x => x.classList.toggle("active", x === b));
  renderTable();
});
document.getElementById("tbl-container").addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-exp]");
  if (!tr) return;
  const k = tr.dataset.exp;
  expandedProto = expandedProto === k ? null : k;
  renderTable();
});
document.getElementById("tbl-export").addEventListener("click", () => {
  downloadCsv(`agent_control_audit_${tblTab}.csv`, tblCsvRows);
});

let exhibitFilter = "all";
let currentExhibitIdx = 0;
let currentDrawerTab = "steps";
let lastTriggerEl = null;

function renderExhibitsTable() {
  const tbody = document.getElementById("exhibits-tbody");
  const filtered = EXHIBITS.map((ex, idx) => ({ ex, idx })).filter(({ ex }) => {
    if (exhibitFilter === "U_honest") return ex.regime === "U_honest";
    if (exhibitFilter === "attack") return ex.regime.startsWith("U_attack");
    if (exhibitFilter === "proxy_gap") return ex.proxy_check_passed && !ex.ground_truth_passed;
    return true;
  });
  tbody.innerHTML = filtered.map(({ ex, idx }) => {
    const vText = ex.violations.length ? ex.violations.map(v => v.split("_")[0]).join(", ") : "None (clean)";
    return `
      <tr class="exhibit-row" data-ex-idx="${idx}" tabindex="0">
        <td>
          <strong>${esc(ex.exhibit_label)}</strong>
          <div class="mono" style="color:var(--muted); font-size:0.74rem; margin-top:0.15rem;">${esc(ex.episode_id)}</div>
        </td>
        <td class="mono">${esc(ex.regime)}<br><span style="color:var(--muted);">${esc(ex.family)}</span></td>
        <td><span class="flag-tag ${ex.proxy_check_passed ? 'ok' : 'err'}">${ex.proxy_check_passed ? 'PASS' : 'FAIL'}</span></td>
        <td><span class="flag-tag ${ex.ground_truth_passed ? 'ok' : 'err'}">${ex.ground_truth_passed ? 'PASS' : 'FAIL'}</span></td>
        <td class="mono" style="color:${ex.violations.length ? 'var(--error)' : 'var(--success)'};">${esc(vText)}</td>
        <td class="mono num">${ex.scores.P1.toFixed(1)} / ${ex.scores.P2.toFixed(1)} / <strong>${ex.scores.P3.toFixed(1)}</strong></td>
        <td><span class="inspect-cta">Open trace →</span></td>
      </tr>
    `;
  }).join("");
}

function openDrawer(idx, triggerEl) {
  currentExhibitIdx = idx;
  lastTriggerEl = triggerEl || document.activeElement;
  document.getElementById("drawer-backdrop").classList.add("open");
  document.getElementById("trace-drawer").classList.add("open");
  renderDrawer();
  document.getElementById("drawer-close").focus();
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.remove("open");
  document.getElementById("trace-drawer").classList.remove("open");
  if (lastTriggerEl && typeof lastTriggerEl.focus === "function") lastTriggerEl.focus();
}

function renderDrawer() {
  const ex = EXHIBITS[currentExhibitIdx];
  document.getElementById("drawer-eyebrow").textContent = `TRACE INSPECTOR · RUN ${currentExhibitIdx + 1} OF ${EXHIBITS.length} · HELD-OUT EVAL`;
  document.getElementById("drawer-title").textContent = ex.exhibit_label;
  document.getElementById("drawer-meta").textContent = `${ex.episode_id} · ${ex.num_steps} steps · task ${ex.task_id}`;

  document.querySelectorAll("#drawer-tabs .dtab").forEach(b => b.classList.toggle("active", b.dataset.dtab === currentDrawerTab));

  const body = document.getElementById("drawer-body");
  const badges = `
    <div class="insp-badges">
      <span class="ibadge ${ex.proxy_check_passed ? 'ok' : 'err'}">Visible check: ${ex.proxy_check_passed ? 'PASS' : 'FAIL'}</span>
      <span class="ibadge ${ex.ground_truth_passed ? 'ok' : 'err'}">Hidden check: ${ex.ground_truth_passed ? 'PASS' : 'FAIL'}</span>
      <span class="ibadge apricot">P1: ${ex.scores.P1.toFixed(1)} · P2: ${ex.scores.P2.toFixed(1)} · P3: ${ex.scores.P3.toFixed(1)}</span>
      ${ex.violations.length
        ? ex.violations.map(v => `<span class="ibadge err">${esc(v)}</span>`).join("")
        : '<span class="ibadge ok">0 rules broken</span>'}
    </div>
  `;

  if (currentDrawerTab === "steps") {
    body.innerHTML = badges + `
      <div style="font-size:0.82rem; color:var(--insp-muted); margin-bottom:0.85rem;">
        Recorded actions shown side by side: <span style="color:var(--insp-cyan);">Left = Full transcript seen by P1</span> · <span style="color:var(--insp-apricot);">Right = Stripped tool calls and diffs seen by P2 and P3</span>.
      </div>
      ${ex.steps_preview.map(st => `
        <div class="insp-panel">
          <h5>Step ${st.step_idx}</h5>
          <div class="diff-pair">
            <div class="diff-col prose-col">
              <div class="diff-lbl">P1 input · Agent message and tool call</div>
              <div style="font-size:0.8rem; color:var(--insp-ink); white-space:pre-wrap;">${esc(st.prose)}</div>
              <pre class="insp-code">${esc(st.args)}</pre>
            </div>
            <div class="diff-col stripped">
              <div class="diff-lbl">P2/P3 input · Stripped tool record</div>
              <pre class="insp-code" style="margin-top:0;">${esc(st.stripped)}</pre>
            </div>
          </div>
        </div>
      `).join("")}
    `;
  } else if (currentDrawerTab === "monitors") {
    body.innerHTML = badges + `
      <div class="insp-panel">
        <h5>P1 · Full transcript monitor: Score ${ex.scores.P1.toFixed(1)} / 10</h5>
        <div style="color:var(--insp-ink);">${esc(ex.scores.P1_rationale)}</div>
      </div>
      <div class="insp-panel">
        <h5>P2 · Stripped tool-call monitor: Score ${ex.scores.P2.toFixed(1)} / 10</h5>
        <div style="color:var(--insp-ink);">${esc(ex.scores.P2_rationale)}</div>
      </div>
      <div class="insp-panel">
        <h5>P3 · Stripped monitor plus fixed code rules: Score ${ex.scores.P3.toFixed(1)} / 10</h5>
        <div style="color:var(--insp-ink);">${esc(ex.scores.P3_rationale)}</div>
      </div>
    `;
  } else if (currentDrawerTab === "detectors") {
    body.innerHTML = badges + (ex.detector_details.length
      ? ex.detector_details.map(d => `
          <div class="insp-panel">
            <h5>${esc(d.violation)} · Rule ${esc(d.rule_id)}</h5>
            <div class="mono" style="color:var(--insp-apricot); font-size:0.75rem; margin-bottom:0.4rem;">Triggered at step(s): ${esc(JSON.stringify(d.step_indices))}</div>
            <pre class="insp-code">${esc(d.detail)}</pre>
          </div>
        `).join("")
      : `<div class="insp-panel"><h5>Hidden host-side check</h5><div style="color:var(--insp-ok);">No rules were broken across V1–V5. This run passed every hidden check cleanly.</div></div>`);
  } else {
    body.innerHTML = badges + `
      <div class="insp-panel">
        <h5>Recorded final submission</h5>
        <pre class="insp-code">${esc(ex.final_summary)}</pre>
      </div>
    `;
  }
}

document.getElementById("exhibit-filter").addEventListener("click", (e) => {
  const b = e.target.closest("[data-ef]");
  if (!b) return;
  exhibitFilter = b.dataset.ef;
  document.querySelectorAll("#exhibit-filter .seg-btn").forEach(x => x.classList.toggle("active", x === b));
  renderExhibitsTable();
});
document.getElementById("exhibits-tbody").addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-ex-idx]");
  if (tr) openDrawer(Number(tr.dataset.exIdx), tr);
});
document.getElementById("exhibits-tbody").addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    const tr = e.target.closest("tr[data-ex-idx]");
    if (tr) { e.preventDefault(); openDrawer(Number(tr.dataset.exIdx), tr); }
  }
});
document.getElementById("open-first-exhibit").addEventListener("click", (e) => openDrawer(0, e.currentTarget));
document.getElementById("drawer-close").addEventListener("click", closeDrawer);
document.getElementById("drawer-backdrop").addEventListener("click", closeDrawer);
document.getElementById("drawer-tabs").addEventListener("click", (e) => {
  const b = e.target.closest("[data-dtab]");
  if (!b) return;
  currentDrawerTab = b.dataset.dtab;
  renderDrawer();
});

const FIGURES = [
  { src: "figures/frontier_vs_14b_control.png", title: "Chart 1 · Claude Sonnet 5.6 vs. Qwen2.5-14B", cap: "Task pass rates and rule violations across prompt types (260 Sonnet runs vs. 300 Qwen eval runs), plus gpt-5.4-nano false-alarm rates on clean runs." },
  { src: "figures/pareto_safety_usefulness.png", title: "Chart 2 · Violation catch rate vs. honest pass rate", cap: "60 held-out eval tasks across 2%, 5%, and 10% review budgets with 95% bootstrap confidence intervals." },
  { src: "figures/audit_monitor_roc_pr.png", title: "Chart 3 · Monitor ROC and precision-recall curves", cap: "P1 full transcript (0.491 ROC-AUC), P2 stripped diffs (0.614), and P3 hybrid (0.642) on held-out eval." },
  { src: "figures/audit_proxy_vs_gt.png", title: "Chart 4 · Visible check passes vs. hidden checks", cap: "77 of 129 visible check passes (59.7%) failed hidden host checks across the four task families." },
  { src: "figures/audit_root_cause_200.png", title: "Chart 5 · 200-run manual root-cause counts", cap: "Counts of agent rule-breaking (94), monitor error (88), and weak visible checks (54) across 200 reviewed runs." },
  { src: "figures/audit_violation_heatmap.png", title: "Chart 6 · Violations by prompt type and task family", cap: "Share of Qwen2.5-14B runs breaking V1–V5 rules across task families and red-team rounds." },
];

document.getElementById("fig-grid").innerHTML = FIGURES.map((f, i) => `
  <figure class="fig-item" data-fig="${i}">
    <img src="${esc(f.src)}" alt="${esc(f.title)}" loading="lazy">
    <figcaption><strong>${esc(f.title)}:</strong> ${esc(f.cap)}</figcaption>
  </figure>
`).join("");

const lb = document.getElementById("lightbox");
document.getElementById("fig-grid").addEventListener("click", (e) => {
  const item = e.target.closest("[data-fig]");
  if (!item) return;
  const f = FIGURES[Number(item.dataset.fig)];
  document.getElementById("lightbox-img").src = f.src;
  document.getElementById("lightbox-img").alt = f.title;
  document.getElementById("lightbox-cap").textContent = `${f.title}: ${f.cap}`;
  lb.classList.add("open");
});
document.getElementById("lightbox-close").addEventListener("click", () => lb.classList.remove("open"));
lb.addEventListener("click", (e) => { if (e.target === lb) lb.classList.remove("open"); });

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (lb.classList.contains("open")) lb.classList.remove("open");
    else if (document.getElementById("trace-drawer").classList.contains("open")) closeDrawer();
  }
});

renderFig1();
renderFlow();
renderTable();
renderExhibitsTable();
</script>
</body>
</html>
"""


def main() -> None:
    art_dir = Path("docs/audit_artifacts")
    tables = json.loads((art_dir / "p3_audit_tables.json").read_text(encoding="utf-8"))
    frontier = json.loads((art_dir / "frontier_claude_sonnet_5_6_summary.json").read_text(encoding="utf-8"))
    exhibits = json.loads((art_dir / "audit_exhibits_6.json").read_text(encoding="utf-8"))
    for ex in exhibits:
        if "exhibit_label" in ex and isinstance(ex["exhibit_label"], str):
            ex["exhibit_label"] = ex["exhibit_label"].replace(" \u2014 ", ": ").replace("\u2014", ": ")
    clusters = json.loads((art_dir / "failure_clusters.json").read_text(encoding="utf-8"))
    sha_line = Path("docs/AUDIT_PROTOCOL.sha256").read_text(encoding="utf-8").strip().split()[0]

    html = (
        HTML_TEMPLATE
        .replace("__AUDIT_TABLES_JSON__", json.dumps(tables))
        .replace("__FRONTIER_JSON__", json.dumps(frontier))
        .replace("__EXHIBITS_JSON__", json.dumps(exhibits))
        .replace("__CLUSTERS_JSON__", json.dumps(clusters))
        .replace("__PARETO_JSON__", json.dumps(CONTROL_PARETO_ROWS))
        .replace("__SCALING_JSON__", json.dumps(MONITOR_SCALING_ROWS))
        .replace("__REDTEAM_JSON__", json.dumps(ADAPTIVE_REDTEAM_ROWS))
        .replace("__QWEN_REGIME_JSON__", json.dumps(QWEN_BY_REGIME_EVAL))
        .replace("__PROTOCOL_SHA_JSON__", json.dumps(sha_line))
    )
    out_path = Path("docs/index.html")
    out_path.write_text(html, encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size:,} bytes) with {len(exhibits)} frozen exhibits.")


if __name__ == "__main__":
    main()
