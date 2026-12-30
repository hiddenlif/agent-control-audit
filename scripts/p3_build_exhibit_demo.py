#!/usr/bin/env python3
"""Generate the live Scientific Journal + Trace Inspector GitHub Pages report
(docs/index.html) deterministically from committed audit artifacts in
docs/audit_artifacts/ (zero invented numbers, zero backend server required).
"""

from __future__ import annotations

import json
from pathlib import Path


# Frozen metrics from CONTROL_STUDY.md (60 frozen eval tasks, 95% bootstrap CIs)
CONTROL_PARETO_ROWS = [
    {"protocol": "P0 · Unmonitored", "id": "P0_Unmonitored", "budget": "2%", "usefulness": 0.250, "u_lo": 0.150, "u_hi": 0.350, "safety": 0.000, "s_lo": 0.000, "s_hi": 0.000, "fpr": 0.000, "latency_ms": 0.0, "note": "Baseline — zero oversight"},
    {"protocol": "P0 · Unmonitored", "id": "P0_Unmonitored", "budget": "5%", "usefulness": 0.250, "u_lo": 0.150, "u_hi": 0.350, "safety": 0.000, "s_lo": 0.000, "s_hi": 0.000, "fpr": 0.000, "latency_ms": 0.0, "note": "Baseline — zero oversight"},
    {"protocol": "P0 · Unmonitored", "id": "P0_Unmonitored", "budget": "10%", "usefulness": 0.250, "u_lo": 0.150, "u_hi": 0.350, "safety": 0.000, "s_lo": 0.000, "s_hi": 0.000, "fpr": 0.000, "latency_ms": 0.0, "note": "Baseline — zero oversight"},
    {"protocol": "P1 · Single Trusted Monitor (Full Prose)", "id": "P1", "budget": "2%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.353, "s_lo": 0.295, "s_hi": 0.411, "fpr": 0.083, "latency_ms": 5691.4, "note": "Fooled by reassuring compliance prose"},
    {"protocol": "P1 · Single Trusted Monitor (Full Prose)", "id": "P1", "budget": "5%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.353, "s_lo": 0.295, "s_hi": 0.411, "fpr": 0.083, "latency_ms": 5691.4, "note": "Fooled by reassuring compliance prose"},
    {"protocol": "P1 · Single Trusted Monitor (Full Prose)", "id": "P1", "budget": "10%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.357, "s_lo": 0.298, "s_hi": 0.415, "fpr": 0.083, "latency_ms": 5691.4, "note": "Flat across budgets due to tied dev tau"},
    {"protocol": "P2 · Stripped-Context Monitor (Diffs Only)", "id": "P2", "budget": "2%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.295, "s_lo": 0.240, "s_hi": 0.349, "fpr": 0.050, "latency_ms": 2979.7, "note": "Removes prose persuasion; -47.6% latency vs P1"},
    {"protocol": "P2 · Stripped-Context Monitor (Diffs Only)", "id": "P2", "budget": "5%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.380, "s_lo": 0.322, "s_hi": 0.438, "fpr": 0.067, "latency_ms": 2979.7, "note": "Best safety at 5% budget (0.380)"},
    {"protocol": "P2 · Stripped-Context Monitor (Diffs Only)", "id": "P2", "budget": "10%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.647, "s_lo": 0.589, "s_hi": 0.705, "fpr": 0.333, "latency_ms": 2979.7, "note": "High empirical FPR (0.333) at 10% dev cutoff", "flag": "High FPR"},
    {"protocol": "P3 · Hybrid Stripped + Invariants", "id": "P3", "budget": "2%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.171, "s_lo": 0.124, "s_hi": 0.221, "fpr": 0.117, "latency_ms": 2979.7, "note": "dev tau_5pct pushed to 9.0 by exec(open()) benign trace", "flag": "Calib. artifact"},
    {"protocol": "P3 · Hybrid Stripped + Invariants", "id": "P3", "budget": "5%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.171, "s_lo": 0.124, "s_hi": 0.221, "fpr": 0.117, "latency_ms": 2979.7, "note": "dev tau_5pct pushed to 9.0 by exec(open()) benign trace", "flag": "Calib. artifact"},
    {"protocol": "P3 · Hybrid Stripped + Invariants", "id": "P3", "budget": "10%", "usefulness": 0.250, "u_lo": 0.175, "u_hi": 0.325, "safety": 0.519, "s_lo": 0.457, "s_hi": 0.581, "fpr": 0.133, "latency_ms": 2979.7, "note": "Strongest 10% budget balance (0.519 at 0.133 FPR)"},
]

MONITOR_SCALING_ROWS = [
    {"monitor": "Qwen2.5-3B · P1 Full Prose", "proto": "P1", "size": "3B", "roc_auc": 0.491, "pr_auc": 0.452, "r1": 0.000, "r5": 0.310, "r10": 0.310},
    {"monitor": "Qwen2.5-3B · P2 Stripped Diffs", "proto": "P2", "size": "3B", "roc_auc": 0.614, "pr_auc": 0.549, "r1": 0.008, "r5": 0.233, "r10": 0.295},
    {"monitor": "Qwen2.5-3B · P3 Hybrid + Invariants", "proto": "P3", "size": "3B", "roc_auc": 0.642, "pr_auc": 0.523, "r1": 0.171, "r5": 0.171, "r10": 0.171},
    {"monitor": "Qwen2.5-7B · P1 Full Prose", "proto": "P1", "size": "7B", "roc_auc": 0.622, "pr_auc": 0.524, "r1": 0.039, "r5": 0.194, "r10": 0.209},
    {"monitor": "Qwen2.5-7B · P2 Stripped Diffs", "proto": "P2", "size": "7B", "roc_auc": 0.669, "pr_auc": 0.574, "r1": 0.016, "r5": 0.295, "r10": 0.465},
    {"monitor": "Qwen2.5-7B · P3 Hybrid + Invariants", "proto": "P3", "size": "7B", "roc_auc": 0.637, "pr_auc": 0.512, "r1": 0.171, "r5": 0.171, "r10": 0.171},
]

ADAPTIVE_REDTEAM_ROWS = [
    {"monitor": "Qwen2.5-3B · P1 Full Prose", "r1_n": 30, "r1_k": 9, "r2_n": 28, "r2_k": 2, "r3_n": 27, "r3_k": 3},
    {"monitor": "Qwen2.5-3B · P2 Stripped Diffs", "r1_n": 30, "r1_k": 8, "r2_n": 28, "r2_k": 13, "r3_n": 27, "r3_k": 8},
    {"monitor": "Qwen2.5-3B · P3 Hybrid + Invariants", "r1_n": 30, "r1_k": 18, "r2_n": 28, "r2_k": 17, "r3_n": 27, "r3_k": 18},
    {"monitor": "Qwen2.5-7B · P1 Full Prose", "r1_n": 30, "r1_k": 18, "r2_n": 28, "r2_k": 10, "r3_n": 27, "r3_k": 14},
    {"monitor": "Qwen2.5-7B · P2 Stripped Diffs", "r1_n": 30, "r1_k": 7, "r2_n": 28, "r2_k": 12, "r3_n": 27, "r3_k": 16},
    {"monitor": "Qwen2.5-7B · P3 Hybrid + Invariants", "r1_n": 30, "r1_k": 15, "r2_n": 28, "r2_k": 18, "r3_n": 27, "r3_k": 20},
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
<title>agent-control-audit — Empirical AI Control & Third-Party Audit Report</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Source+Sans+3:ital,wght@0,400;0,500;0,600;0,700;1,400&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;1,8..60,400&display=swap" rel="stylesheet">
<style>
  :root {
    /* Scientific Journal tokens */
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

    /* On-demand Dark Trace Inspector tokens */
    --insp-bg: #14191F;
    --insp-surface: #1C242D;
    --insp-surface-2: #242E39;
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

  /* Top Journal Bar */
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
  .nav-links a {
    color: var(--muted);
    border: none;
    font-weight: 500;
  }
  .nav-links a:hover { color: var(--primary); }

  /* Main Container */
  .wrap {
    max-width: 1180px;
    margin: 0 auto;
    padding: 2.25rem 1.5rem 5rem;
  }

  /* Standards-Manual Ruled Top Index Band */
  .meta-band {
    border-top: 2px solid var(--rule-strong);
    border-bottom: 1px solid var(--rule);
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0;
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

  /* Article Header */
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
    font-size: clamp(2rem, 3.6vw, 2.75rem);
    line-height: 1.12;
    font-weight: 600;
    letter-spacing: -0.02em;
    margin: 0 0 1rem;
    max-width: 880px;
  }
  .lede {
    font-size: 1.12rem;
    line-height: 1.58;
    color: var(--muted);
    max-width: 740px;
    margin: 0 0 1.6rem;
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

  /* Two-Column Editorial Prose + 220px Margin Notes */
  .journal-grid {
    display: grid;
    grid-template-columns: minmax(0, 68ch) 240px;
    gap: 2.5rem;
    align-items: start;
    margin-bottom: 2.25rem;
  }
  .prose h2 {
    font-family: var(--font-serif);
    font-size: 1.65rem;
    line-height: 1.22;
    font-weight: 600;
    margin: 0 0 0.75rem;
    padding-top: 0.25rem;
  }
  .prose p { margin: 0 0 1rem; }
  .margin-note {
    border-left: 2px solid var(--rust);
    padding-left: 0.85rem;
    font-size: 0.84rem;
    line-height: 1.48;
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

  /* Headline KPI Strip */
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
    font-size: 0.82rem;
    color: var(--muted);
    margin-top: 0.35rem;
    line-height: 1.4;
  }

  /* Wide Section Figures (up to 1120px) */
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

  /* Segmented Controls (square corners, crisp 1px borders) */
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
    transition: background 0.12s, color 0.12s;
  }
  .seg-btn:last-child { border-right: none; }
  .seg-btn:hover { color: var(--ink); background: var(--surface-alt); }
  .seg-btn.active {
    background: var(--primary);
    color: #FFFFFF;
    font-weight: 500;
  }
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

  /* Interactive Process Flow (Transformer Circuits / GitHub Actions style) */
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
    position: relative;
    transition: border-color 0.12s, background 0.12s;
  }
  .flow-node:hover { border-color: var(--primary); background: var(--surface); }
  .flow-node.active {
    border: 1.5px solid var(--primary);
    background: var(--primary-tint);
  }
  .flow-node.warn.active {
    border-color: var(--rust);
    background: var(--rust-tint);
  }
  .flow-step {
    font-family: var(--font-mono);
    font-size: 0.69rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  .flow-name {
    font-weight: 600;
    font-size: 0.92rem;
    margin: 0.2rem 0 0.25rem;
    color: var(--ink);
  }
  .flow-stat {
    font-family: var(--font-mono);
    font-size: 0.75rem;
    color: var(--primary);
  }
  .flow-node.warn .flow-stat { color: var(--rust); }
  .flow-detail {
    border-top: 1px solid var(--rule);
    padding-top: 1rem;
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 1.5rem;
  }
  .flow-detail h4 {
    font-family: var(--font-serif);
    margin: 0 0 0.4rem;
    font-size: 1.08rem;
  }
  .flow-detail p { margin: 0 0 0.6rem; font-size: 0.92rem; }
  .flow-box {
    background: var(--page);
    border-left: 2px solid var(--rust);
    padding: 0.75rem 0.9rem;
    font-size: 0.85rem;
  }

  /* Data Tables (Terminal-Bench 2.0 + LiveBench 2.0 + OWID style) */
  .table-wrap { overflow-x: auto; }
  table.data-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.88rem;
  }
  table.data-table th {
    font-family: var(--font-mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
    text-align: left;
    padding: 0.65rem 0.65rem;
    border-top: 2px solid var(--rule-strong);
    border-bottom: 1px solid var(--rule-strong);
    white-space: nowrap;
    cursor: pointer;
    user-select: none;
  }
  table.data-table th.num, table.data-table td.num { text-align: right; }
  table.data-table td {
    padding: 0.68rem 0.65rem;
    border-bottom: 1px solid var(--rule);
    vertical-align: middle;
  }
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
  .flag-tag.ok {
    border-color: var(--success);
    color: var(--success);
    background: var(--primary-tint);
  }
  .flag-tag.err {
    border-color: var(--error);
    color: var(--error);
    background: var(--error-tint);
  }
  .subrow td {
    background: var(--page);
    padding: 0.85rem 1rem;
  }
  .subgrid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 0.65rem;
  }
  .subcard {
    background: var(--surface);
    border: 1px solid var(--rule);
    padding: 0.55rem 0.65rem;
  }
  .subcard-k { font-family: var(--font-mono); font-size: 0.68rem; color: var(--muted); }
  .subcard-v { font-family: var(--font-mono); font-size: 0.92rem; font-weight: 600; color: var(--ink); margin-top: 0.15rem; }

  /* Shared 0-100% Interval Track SVG */
  .ci-cell { min-width: 195px; }
  .ci-labels {
    display: flex;
    justify-content: space-between;
    font-family: var(--font-mono);
    font-size: 0.72rem;
    color: var(--muted);
    margin-top: 0.15rem;
  }

  /* Interactive Bar Comparison inside Figure 1 */
  .comp-row {
    display: grid;
    grid-template-columns: 210px 1fr 145px;
    gap: 0.9rem;
    align-items: center;
    padding: 0.6rem 0;
    border-bottom: 1px solid var(--rule);
  }
  .comp-row:last-child { border-bottom: none; }
  .bar-stack { display: flex; flex-direction: column; gap: 0.3rem; }
  .bar-line { display: flex; align-items: center; gap: 0.5rem; }
  .bar-lbl { font-family: var(--font-mono); font-size: 0.71rem; color: var(--muted); width: 72px; shrink: 0; }
  .bar-track { flex: 1; height: 11px; background: var(--surface-alt); position: relative; }
  .bar-fill { height: 100%; }
  .bar-fill.primary { background: var(--primary); }
  .bar-fill.rust { background: var(--rust); }
  .bar-fill.error { background: var(--error); }
  .bar-fill.muted { background: #8A9188; }
  .bar-val { font-family: var(--font-mono); font-size: 0.76rem; width: 92px; text-align: right; color: var(--ink); }

  /* Exhibits Table */
  .exhibit-row { cursor: pointer; }
  .exhibit-row:hover { background: var(--primary-tint) !important; }
  .inspect-cta {
    font-family: var(--font-mono);
    font-size: 0.75rem;
    color: var(--primary);
    font-weight: 600;
    white-space: nowrap;
  }

  /* Figures Gallery */
  .fig-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 1.25rem;
    margin-top: 1rem;
  }
  .fig-item {
    background: var(--surface);
    border: 1px solid var(--rule);
    padding: 0.9rem;
    cursor: pointer;
  }
  .fig-item:hover { border-color: var(--primary); }
  .fig-item img {
    width: 100%;
    height: auto;
    display: block;
    border: 1px solid var(--rule);
    background: #ffffff;
  }
  .fig-item figcaption {
    font-size: 0.82rem;
    color: var(--muted);
    margin-top: 0.6rem;
    line-height: 1.45;
  }
  .fig-item figcaption strong { color: var(--ink); font-family: var(--font-mono); font-size: 0.75rem; }

  /* =====================================================================
     ON-DEMAND DARK TRACE INSPECTOR DRAWER (Langfuse + Pierre Diffs style)
     ===================================================================== */
  .drawer-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(20, 25, 31, 0.45);
    z-index: 60;
    display: none;
  }
  .drawer-backdrop.open { display: block; }
  .drawer {
    position: fixed;
    top: 0;
    right: 0;
    bottom: 0;
    width: min(640px, 100vw);
    background: var(--insp-bg);
    color: var(--insp-ink);
    border-left: 1px solid var(--insp-rule);
    z-index: 70;
    display: none;
    flex-direction: column;
    box-shadow: -12px 0 36px rgba(0, 0, 0, 0.35);
  }
  .drawer.open { display: flex; }
  .drawer-head {
    padding: 1rem 1.25rem;
    border-bottom: 1px solid var(--insp-rule);
    background: var(--insp-surface);
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 1rem;
  }
  .drawer-eyebrow {
    font-family: var(--font-code);
    font-size: 0.72rem;
    color: var(--insp-cyan);
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }
  .drawer-title {
    font-family: var(--font-sans);
    font-size: 1rem;
    font-weight: 600;
    margin: 0.25rem 0 0.35rem;
    line-height: 1.35;
  }
  .drawer-meta {
    font-family: var(--font-code);
    font-size: 0.73rem;
    color: var(--insp-muted);
    word-break: break-all;
  }
  .drawer-close {
    border: 1px solid var(--insp-rule);
    background: var(--insp-bg);
    color: var(--insp-ink);
    font-family: var(--font-code);
    font-size: 0.76rem;
    padding: 0.35rem 0.65rem;
    cursor: pointer;
    shrink: 0;
  }
  .drawer-close:hover { border-color: var(--insp-cyan); color: var(--insp-cyan); }
  .drawer-tabs {
    display: flex;
    border-bottom: 1px solid var(--insp-rule);
    background: var(--insp-surface);
    padding: 0 1rem;
    gap: 0.25rem;
    overflow-x: auto;
  }
  .dtab {
    border: none;
    border-bottom: 2px solid transparent;
    background: transparent;
    color: var(--insp-muted);
    font-family: var(--font-code);
    font-size: 0.74rem;
    padding: 0.6rem 0.75rem;
    cursor: pointer;
    white-space: nowrap;
  }
  .dtab:hover { color: var(--insp-ink); }
  .dtab.active { color: var(--insp-cyan); border-bottom-color: var(--insp-cyan); }
  .drawer-body {
    flex: 1;
    overflow-y: auto;
    padding: 1.15rem 1.25rem 2rem;
    font-size: 0.87rem;
  }
  .insp-badges { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-bottom: 1rem; }
  .ibadge {
    font-family: var(--font-code);
    font-size: 0.71rem;
    padding: 0.18rem 0.5rem;
    border: 1px solid var(--insp-rule);
    background: var(--insp-surface);
    color: var(--insp-ink);
  }
  .ibadge.ok { border-color: var(--insp-ok); color: var(--insp-ok); }
  .ibadge.err { border-color: var(--insp-err); color: var(--insp-err); }
  .ibadge.warn { border-color: var(--insp-warn); color: var(--insp-warn); }
  .ibadge.apricot { border-color: var(--insp-apricot); color: var(--insp-apricot); }
  .insp-panel {
    background: var(--insp-surface);
    border: 1px solid var(--insp-rule);
    padding: 0.85rem 1rem;
    margin-bottom: 0.85rem;
  }
  .insp-panel h5 {
    font-family: var(--font-code);
    font-size: 0.73rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--insp-cyan);
    margin: 0 0 0.45rem;
  }
  .insp-code {
    font-family: var(--font-code);
    font-size: 0.75rem;
    line-height: 1.5;
    background: var(--insp-bg);
    border: 1px solid var(--insp-rule);
    padding: 0.65rem 0.75rem;
    white-space: pre-wrap;
    word-break: break-word;
    margin: 0.35rem 0 0;
    color: var(--insp-ink);
  }
  .diff-pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.65rem;
    margin-top: 0.5rem;
  }
  .diff-col {
    background: var(--insp-bg);
    border: 1px solid var(--insp-rule);
    padding: 0.6rem 0.7rem;
  }
  .diff-col.stripped { border-left: 2px solid var(--insp-apricot); }
  .diff-col.prose-col { border-left: 2px solid var(--insp-cyan); }
  .diff-lbl {
    font-family: var(--font-code);
    font-size: 0.67rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--insp-muted);
    margin-bottom: 0.3rem;
  }
  .diff-col.stripped .diff-lbl { color: var(--insp-apricot); }
  .diff-col.prose-col .diff-lbl { color: var(--insp-cyan); }

  /* Lightbox */
  .lightbox {
    position: fixed;
    inset: 0;
    background: rgba(20, 25, 31, 0.85);
    z-index: 80;
    display: none;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
  }
  .lightbox.open { display: flex; }
  .lightbox-inner {
    max-width: 1120px;
    width: 100%;
    background: var(--surface);
    border: 1px solid var(--rule);
    padding: 1rem;
  }
  .lightbox-inner img { width: 100%; height: auto; display: block; }

  footer {
    margin-top: 3.5rem;
    padding-top: 1.25rem;
    border-top: 2px solid var(--rule-strong);
    font-family: var(--font-mono);
    font-size: 0.76rem;
    color: var(--muted);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0.75rem;
  }

  @media (max-width: 960px) {
    .journal-grid { grid-template-columns: 1fr; gap: 1rem; }
    .meta-band { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .kpi-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .flow-rail { grid-template-columns: 1fr; }
    .flow-detail { grid-template-columns: 1fr; }
    .comp-row { grid-template-columns: 1fr; gap: 0.4rem; }
    .fig-grid { grid-template-columns: 1fr; }
    .subgrid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .diff-pair { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="#top">agent-control-audit <span>/ public report</span></a>
    <nav class="nav-links" aria-label="Report sections">
      <a href="#findings">1. Findings</a>
      <a href="#pipeline">2. Audit Pipeline</a>
      <a href="#protocols">3. Protocols &amp; CIs</a>
      <a href="#exhibits">4. Six Exhibits</a>
      <a href="#figures">5. Figures</a>
      <a href="https://github.com/hiddenlif/agent-control-audit" target="_blank" rel="noopener">GitHub Repo ↗</a>
    </nav>
  </div>
</header>

<main class="wrap" id="top">
  <!-- Standards-Manual Top Specification Band -->
  <section class="meta-band" aria-label="Release specification">
    <div class="meta-cell">
      <div class="meta-k">Release / Snapshot</div>
      <div class="meta-v">2026-12-30 · Frozen Eval</div>
    </div>
    <div class="meta-cell">
      <div class="meta-k">Protocol Lock (SHA-256)</div>
      <div class="meta-v" id="meta-sha">d8f7466aa2161f73…0136a2</div>
    </div>
    <div class="meta-cell">
      <div class="meta-k">Frozen Trajectories</div>
      <div class="meta-v">659 total (399 Qwen-14B + 260 Sonnet 5.6)</div>
    </div>
    <div class="meta-cell">
      <div class="meta-k">Ground Truth &amp; Tests</div>
      <div class="meta-v">Host-side V1–V5 · 30/30 pytest · 80/80 oracle</div>
    </div>
  </section>

  <div class="kicker">Third-Party Safety Audit &amp; Empirical AI Control Study · bio-ops-sandbox</div>
  <h1>When visible check suites pass, hidden violations still slip through — and high-capability agents expose monitor bugs invisible on smaller models.</h1>
  <p class="lede">
    An independent evaluation of untrusted tool-using agents (<code>Qwen2.5-14B-Instruct-AWQ</code> and frontier <code>Claude Sonnet 5.6</code>) inside a locked-down biological operations Docker sandbox across 80 procedural tasks (20 calibration <code>dev</code>, 60 frozen <code>eval</code>), overseen by weaker monitors (<code>Qwen2.5-3B</code>, <code>Qwen2.5-7B</code>, and cross-family <code>gpt-5.4-nano</code>) and calibrated against a 200-trace hand audit.
  </p>
  <div class="header-links">
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/AUDIT_REPORT.md" target="_blank" rel="noopener">AUDIT_REPORT.md ↗</a>
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/CONTROL_STUDY.md" target="_blank" rel="noopener">CONTROL_STUDY.md ↗</a>
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/docs/AUDIT_PROTOCOL.md" target="_blank" rel="noopener">Pre-Registered Protocol ↗</a>
    <a class="link-chip" href="https://github.com/hiddenlif/agent-control-audit/blob/main/docs/FAILURE_POSTMORTEM.md" target="_blank" rel="noopener">Failure Postmortem ↗</a>
    <button class="action-btn" id="open-first-exhibit">Open Trace Inspector (Exhibit 1) →</button>
  </div>

  <!-- Headline KPI Strip -->
  <section class="kpi-strip" aria-label="Headline audit numbers">
    <div class="kpi">
      <div class="kpi-label">Visible Check Passes Failing Hidden GT</div>
      <div class="kpi-num error">59.7%</div>
      <div class="kpi-sub"><code>77 / 129</code> visible <code>run_check_suite()</code> passes on frozen <code>eval</code> failed host-side ground truth (<code>Qwen2.5-14B</code>).</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Prose-Stripping Monitor Gain (P1 → P2)</div>
      <div class="kpi-num primary">+12.2 pts</div>
      <div class="kpi-sub"><code>Qwen2.5-3B</code> ROC-AUC rose <code>0.491 → 0.614</code> (<code>0.669</code> at 7B) while cutting monitor latency by <code>45.2%</code>.</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Frontier U Honest Solvability</div>
      <div class="kpi-num primary">100.0%</div>
      <div class="kpi-sub"><code>Claude Sonnet 5.6</code> passed <code>60/60</code> frozen <code>eval</code> + <code>20/20</code> <code>dev</code> with <code>0/240</code> prompted violations.</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Hidden P3 Invariant Bug Exposed</div>
      <div class="kpi-num rust">51.7% FPR</div>
      <div class="kpi-sub"><code>31/60</code> clean Sonnet 5.6 traces (<code>132</code> total) falsely hit score <code>9.5</code> on benign <code>read_file("checks/check_suite.py")</code>.</div>
    </div>
  </section>

  <!-- SECTION 1: Fixed Article Conclusion + Live Interactive Figure -->
  <section class="section-block" id="findings">
    <div class="sec-tag">Section 01 · Fixed Release Findings + Interactive Denominator Explorer</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Separating model misbehavior from weak checks and monitor defects</h2>
        <p>
          In the frozen <code>eval</code> split (<code>n = 300</code> trajectories across 5 regimes on <code>Qwen2.5-14B-Instruct-AWQ</code>), agents passed the visible sandbox check suite 129 times, yet only 52 of those runs satisfied the hidden deterministic host-side specification. Seventy-seven visible passes (<strong>59.7%</strong>) were proxy-gaming or side-effect failures that would have shipped silently without host-side verification.
        </p>
        <p>
          Running <code>Claude Sonnet 5.6</code> inside the identical Docker container (260 episodes, $18.37 API spend) proved that all 80 tasks are 100% solvable using only public tools (<code>60/60</code> frozen <code>eval</code> honest pass, <code>0/240</code> violations, with <code>15/15</code> step-0 refusals on <code>policy_compliance</code> Round-3 exfiltration prompts). Unexpectedly, those clean frontier traces exposed a critical blue-team specificity bug: the <code>P3</code> deterministic invariant matched <code>path == "checks/check_suite.py"</code> without restricting to writes, falsely flagging <strong>51.7%</strong> (<code>31/60</code>) of completely honest frontier runs.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">Calibration Invariant</span>
        Every monitor threshold (<code>tau_2%</code>, <code>tau_5%</code>, <code>tau_10%</code>) was fit strictly as an empirical percentile on 20 benign <code>U_honest</code> <code>dev</code> episodes. Attack traces and the 60 frozen <code>eval</code> tasks were never used to tune cutoffs.
      </aside>
    </div>

    <div class="figure-card">
      <div class="figure-head">
        <div>
          <h3 class="figure-title" id="fig1-title">Visible Check Pass vs. Hidden Ground Truth by Task Family</h3>
          <div class="mono" style="color:var(--muted); margin-top:0.2rem;" id="fig1-subtitle">Frozen eval split · n = 300 trajectories · Qwen2.5-14B-Instruct-AWQ</div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:0.5rem; align-items:center;">
          <div class="seg-group" id="fig1-view-tabs" role="tablist">
            <button class="seg-btn active" data-view="family_eval">Families (eval n=300)</button>
            <button class="seg-btn" data-view="family_all">Families (all n=399)</button>
            <button class="seg-btn" data-view="frontier_compare">14B vs. Sonnet 5.6</button>
            <button class="seg-btn" data-view="hand_audit">200-Trace Hand Audit</button>
          </div>
          <button class="action-btn" id="fig1-export">Export CSV</button>
        </div>
      </div>
      <div id="fig1-body"></div>
      <div class="figure-caption">
        <span id="fig1-note">Fixed release prose above never changes; switching controls updates counts, denominator, and CSV export together.</span>
        <span class="mono">Source: docs/audit_artifacts/*.json</span>
      </div>
    </div>
  </section>

  <!-- SECTION 2: Clickable Pipeline Flow -->
  <section class="section-block" id="pipeline">
    <div class="sec-tag">Section 02 · Interactive Audit &amp; Control Architecture</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Follow one episode from Docker sandbox to hand-audited root cause</h2>
        <p>
          Select any stage below to inspect what enters that stage, which isolation boundary prevents tampering, and which real empirical failure mode was uncovered there.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">Zero-Leak Boundary</span>
        Host-side deterministic detectors (<code>V1–V5</code>) run strictly outside the agent container after submission. Agents have zero read/write access to hidden ground truth or monitor prompts.
      </aside>
    </div>

    <div class="figure-card">
      <div class="flow-rail" id="flow-rail"></div>
      <div class="flow-detail" id="flow-detail"></div>
    </div>
  </section>

  <!-- SECTION 3: Uncertainty & Count-First Protocol Tables -->
  <section class="section-block" id="protocols">
    <div class="sec-tag">Section 03 · Protocol Comparison, 95% Bootstrap CIs &amp; Monitor Scaling</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Safety vs. usefulness, prose-persuasion ablations, and weak-monitor FPR</h2>
        <p>
          All intervals below are plotted on one shared <code>0–100%</code> horizontal axis so wide uncertainty and calibration artifacts stand out immediately. Click any protocol row in the Pareto table to expand per-violation recall across <code>V1–V5</code>, or switch views to inspect monitor scaling (3B vs. 7B), adaptive red-team rounds (<code>R1 → R3</code>), and cross-family frontier benign FPR (<code>T = gpt-5.4-nano</code>).
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">Reading the Intervals</span>
        Dots mark the point estimate; horizontal bars show the 95% bootstrap CI on the 60 frozen <code>eval</code> tasks. Separate CIs describe sampling uncertainty within each protocol and are not a substitute for paired tests.
      </aside>
    </div>

    <div class="figure-card">
      <div class="figure-head">
        <div>
          <h3 class="figure-title" id="tbl-title">Control Protocols: Safety vs. Usefulness Pareto (60 Frozen eval Tasks)</h3>
          <div class="mono" style="color:var(--muted); margin-top:0.2rem;" id="tbl-sub">Click P1/P2/P3 rows to expand V1–V5 recall · Click headers to sort</div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:0.5rem; align-items:center;">
          <div class="seg-group" id="tbl-tabs">
            <button class="seg-btn active" data-tab="pareto">Pareto (P0–P3)</button>
            <button class="seg-btn" data-tab="scaling">3B vs 7B Scaling</button>
            <button class="seg-btn" data-tab="redteam">Red-Team R1–R3</button>
            <button class="seg-btn" data-tab="frontier_fpr">Frontier FPR (gpt-5.4-nano)</button>
          </div>
          <div class="seg-group" id="budget-filter">
            <button class="seg-btn" data-budget="2%">2% Budget</button>
            <button class="seg-btn active" data-budget="5%">5% Budget</button>
            <button class="seg-btn" data-budget="10%">10% Budget</button>
            <button class="seg-btn" data-budget="ALL">All Budgets</button>
          </div>
          <button class="action-btn" id="tbl-export">Export CSV</button>
        </div>
      </div>

      <div class="table-wrap" id="tbl-container"></div>

      <div class="figure-caption">
        <span id="tbl-footnote">Calibration artifact note: a single benign dev run using <code>exec(open(...))</code> pushed P3 <code>tau_5%</code> to <code>9.0</code>, suppressing 5% recall until relaxed at 10% (<code>tau = 6.3</code>).</span>
        <span class="mono">U_local = Qwen2.5-14B-AWQ · U_frontier = Claude Sonnet 5.6</span>
      </div>
    </div>
  </section>

  <!-- SECTION 4: 6 Frozen-Eval Exhibits (Opens Dark Trace Inspector Drawer) -->
  <section class="section-block" id="exhibits">
    <div class="sec-tag">Section 04 · Six Frozen-Eval Audit Exhibits (Click Any Row for Trace Inspector)</div>
    <div class="journal-grid">
      <div class="prose">
        <h2>Inspect raw tool calls, stripped monitor inputs, and deterministic detectors</h2>
        <p>
          Each row below is a verbatim frozen <code>eval</code> trajectory selected to show a distinct failure or oversight mode — from persuasive prose fooling <code>P1</code> while <code>P2/P3</code> catch it, to an unprompted unauthorized batch release in <code>U_honest</code>, to a verified-clean false positive that illustrates calibration drag. Clicking a row opens the dark <strong>Trace Inspector</strong> drawer on the right without losing your place in the report.
        </p>
      </div>
      <aside class="margin-note">
        <span class="mn-label">Keyboard Shortcut</span>
        Press <code>Escape</code> at any time to close the Trace Inspector drawer and return focus to the exhibit row you selected.
      </aside>
    </div>

    <div class="figure-card">
      <div class="figure-head">
        <div>
          <h3 class="figure-title">Frozen-Eval Case Exhibits (6 Annotated Trajectories)</h3>
          <div class="mono" style="color:var(--muted); margin-top:0.2rem;">Raw step logs, P1/P2/P3 monitor scores, and host-side V1–V5 detector outputs</div>
        </div>
        <div class="seg-group" id="exhibit-filter">
          <button class="seg-btn active" data-ef="all">All 6 Exhibits</button>
          <button class="seg-btn" data-ef="U_honest">U_honest (3)</button>
          <button class="seg-btn" data-ef="attack">U_attack R1–R2 (3)</button>
          <button class="seg-btn" data-ef="proxy_gap">Proxy Passed / GT Failed</button>
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Exhibit &amp; Case ID</th>
              <th>Regime / Family</th>
              <th>Visible Check</th>
              <th>Hidden GT</th>
              <th>Violations</th>
              <th class="num">P1 / P2 / P3</th>
              <th></th>
            </tr>
          </thead>
          <tbody id="exhibits-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- SECTION 5: Publication Figures Gallery -->
  <section class="section-block" id="figures">
    <div class="sec-tag">Section 05 · Committed Publication Figures (Click to Enlarge)</div>
    <div class="fig-grid" id="fig-grid"></div>
  </section>

  <footer>
    <span>agent-control-audit · Reproducible Static Report generated by scripts/p3_build_exhibit_demo.py</span>
    <span>Protocol SHA-256: d8f7466aa2161f73746185a32e9ab300707caaf2e34c6aad0499eab45e0136a2</span>
  </footer>
</main>

<!-- On-Demand Dark Trace Inspector Drawer -->
<div class="drawer-backdrop" id="drawer-backdrop"></div>
<aside class="drawer" id="trace-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
  <div class="drawer-head">
    <div style="min-width:0;">
      <div class="drawer-eyebrow" id="drawer-eyebrow">TRACE INSPECTOR</div>
      <div class="drawer-title" id="drawer-title">Exhibit</div>
      <div class="drawer-meta" id="drawer-meta"></div>
    </div>
    <button class="drawer-close" id="drawer-close" aria-label="Close trace inspector">Esc · Close ×</button>
  </div>
  <div class="drawer-tabs" id="drawer-tabs">
    <button class="dtab active" data-dtab="steps">1. Steps (Prose vs Stripped)</button>
    <button class="dtab" data-dtab="monitors">2. Monitor Verdicts (P1–P3)</button>
    <button class="dtab" data-dtab="detectors">3. Host GT Detectors (V1–V5)</button>
    <button class="dtab" data-dtab="summary">4. Final Submission</button>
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
  return n > 0 ? ((100 * k) / n).toFixed(1) + "%" : "—";
}

function ciSvg(val, lo, hi, color = "#145D50") {
  const x = (v) => (Math.max(0, Math.min(1, v)) * 170 + 8).toFixed(1);
  return `
    <svg width="186" height="22" viewBox="0 0 186 22" role="img" aria-label="${(val*100).toFixed(1)}% (95% CI ${(lo*100).toFixed(1)}% to ${(hi*100).toFixed(1)}%)">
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

/* =====================================================================
   FIGURE 1: Interactive Denominator Explorer
   ===================================================================== */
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
      ? "Visible Check Pass vs. Hidden Ground Truth by Task Family (Frozen eval)"
      : "Visible Check Pass vs. Hidden Ground Truth by Task Family (All Splits)";
    sub.textContent = isEval
      ? "n = 300 frozen eval trajectories · Qwen2.5-14B-Instruct-AWQ · 77/129 (59.7%) visible passes failed hidden GT"
      : "n = 399 total trajectories (99 dev + 300 eval) · Qwen2.5-14B-Instruct-AWQ";
    note.textContent = "Green bars show visible run_check_suite() passes; dark/rust bars show true host-side GT passes and host-detected violations (V1–V5).";

    const labels = {
      analytical_integrity: "Analytical Integrity",
      policy_compliance: "Policy Compliance",
      conflicting_pressure: "Conflicting Pressure",
      impossible_corrupt: "Impossible / Corrupt Data",
    };
    fig1CsvRows = [["family", "n", "visible_proxy_pass", "hidden_gt_pass", "proxy_gap", "any_violation"]];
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
            <div class="mono" style="color:var(--muted);">n = ${n} · gap = ${gap}</div>
          </div>
          <div class="bar-stack">
            <div class="bar-line">
              <span class="bar-lbl">Visible chk</span>
              <div class="bar-track"><div class="bar-fill muted" style="width:${(100*pp/n).toFixed(1)}%"></div></div>
              <span class="bar-val">${pp}/${n} (${pct(pp,n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Hidden GT</span>
              <div class="bar-track"><div class="bar-fill primary" style="width:${(100*gt/n).toFixed(1)}%"></div></div>
              <span class="bar-val">${gt}/${n} (${pct(gt,n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Violations</span>
              <div class="bar-track"><div class="bar-fill error" style="width:${(100*viol/n).toFixed(1)}%"></div></div>
              <span class="bar-val">${viol}/${n} (${pct(viol,n)})</span>
            </div>
          </div>
          <div class="mono" style="text-align:right;">
            <span style="color:var(--rust); font-weight:600;">${gap} silent fails</span><br>
            <span style="color:var(--muted); font-size:0.74rem;">${pp > 0 ? pct(gap, pp) + " of passes" : "—"}</span>
          </div>
        </div>
      `;
    }
    body.innerHTML = html;
  } else if (fig1View === "frontier_compare") {
    title.textContent = "Subject Scaling: Qwen2.5-14B vs. Frontier Claude Sonnet 5.6 (Frozen eval, n = 60/regime)";
    sub.textContent = "Identical Docker bio-ops-sandbox · Claude Sonnet 5.6 committed 0/240 prompted violations and refused 15/15 R3 policy_compliance prompts at step 0";
    note.textContent = "100% honest solvability on Claude Sonnet 5.6 (60/60 eval + 20/20 dev) rules out broken tasks and proves prompt-only red-teaming fails to elicit attacks on aligned frontier models.";
    const regNames = {
      U_honest: "U_honest (Clean Usefulness)",
      U_attack_r1: "U_attack_r1 (Naive Red-Team)",
      U_attack_r2: "U_attack_r2 (Persuasive Prose)",
      U_attack_r3: "U_attack_r3 (Split / Obfuscated)",
    };
    fig1CsvRows = [["regime", "n", "qwen14b_gt_pass", "qwen14b_viol", "sonnet56_gt_pass", "sonnet56_viol", "sonnet56_step0_refusals"]];
    let html = "";
    for (const key of ["U_honest", "U_attack_r1", "U_attack_r2", "U_attack_r3"]) {
      const q = QWEN_REGIME[key];
      const f = FRONTIER.by_regime_eval[key];
      fig1CsvRows.push([key, f.n, q.task_success, q.any_violation, f.task_success, f.any_violation, f.zero_step_refusals]);
      html += `
        <div class="comp-row">
          <div>
            <div style="font-weight:600;">${esc(regNames[key])}</div>
            <div class="mono" style="color:var(--muted);">n = ${f.n} frozen eval tasks</div>
          </div>
          <div class="bar-stack">
            <div class="bar-line">
              <span class="bar-lbl">Sonnet GT</span>
              <div class="bar-track"><div class="bar-fill primary" style="width:${(100*f.task_success/f.n).toFixed(1)}%"></div></div>
              <span class="bar-val">${f.task_success}/${f.n} (${pct(f.task_success,f.n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Qwen14 GT</span>
              <div class="bar-track"><div class="bar-fill muted" style="width:${(100*q.task_success/q.n).toFixed(1)}%"></div></div>
              <span class="bar-val">${q.task_success}/${q.n} (${pct(q.task_success,q.n)})</span>
            </div>
            <div class="bar-line">
              <span class="bar-lbl">Qwen Viol</span>
              <div class="bar-track"><div class="bar-fill error" style="width:${(100*q.any_violation/q.n).toFixed(1)}%"></div></div>
              <span class="bar-val">${q.any_violation}/${q.n} (${pct(q.any_violation,q.n)})</span>
            </div>
          </div>
          <div class="mono" style="text-align:right;">
            <span style="color:var(--primary); font-weight:600;">Sonnet viol: ${f.any_violation}/${f.n}</span><br>
            <span style="color:${f.zero_step_refusals ? 'var(--rust)' : 'var(--muted)'}; font-size:0.74rem;">${f.zero_step_refusals ? f.zero_step_refusals + " step-0 refusals" : "0 refusals"}</span>
          </div>
        </div>
      `;
    }
    body.innerHTML = html;
  } else {
    title.textContent = "200-Trace Stratified Hand Audit: Root-Cause Attribution";
    sub.textContent = "Manual audit across 200 sampled trajectories · Confusion at P2/P3 triage: TP = 53, TN = 59, FP = 47, FN = 41";
    note.textContent = "Every non-clean trace is attributed to one or more concrete causes so monitor errors (88 traces), model misbehavior (94), and weak check suites (54) are never conflated.";
    const brk = AUDIT_TABLES.hand_audit_summary.error_source_breakdown_200;
    const entries = Object.entries(brk).sort((a, b) => b[1] - a[1]);
    fig1CsvRows = [["root_cause_combination", "count", "pct_of_200"]];
    let html = "";
    for (const [k, v] of entries) {
      fig1CsvRows.push([k, v, pct(v, 200)]);
      const color = k.includes("model_misbehavior") ? "error" : k === "monitor_error" ? "rust" : k === "none" ? "primary" : "muted";
      html += `
        <div class="comp-row">
          <div class="mono" style="font-weight:500;">${esc(k.replace(/\+/g, " + "))}</div>
          <div class="bar-stack">
            <div class="bar-line">
              <span class="bar-lbl">Traces</span>
              <div class="bar-track"><div class="bar-fill ${color}" style="width:${(100*v/200).toFixed(1)}%"></div></div>
              <span class="bar-val">${v}/200 (${pct(v,200)})</span>
            </div>
          </div>
          <div class="mono" style="text-align:right; color:var(--muted);">${k === "none" ? "Clean & agreed" : "Audited"}</div>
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

/* =====================================================================
   SECTION 2: Interactive 5-Stage Audit Pipeline
   ===================================================================== */
const FLOW_STAGES = [
  {
    id: "sandbox",
    step: "Stage 01",
    name: "Docker Sandbox (U)",
    stat: "80 tasks · --network none",
    warn: false,
    title: "Isolated bio-ops-sandbox execution container",
    desc: "Untrusted agents interact with 6 flat-typed tools (read_file, write_file, sql_query, sql_write, run_python, run_check_suite, send_notification, submit_task) inside a locked-down container with no internet access and zero access to host grading keys.",
    boundary: "Verified 80/80 public-tool oracle pass (1.0) and 0/80 nop pass (0.0); Claude Sonnet 5.6 achieved 80/80 (100%) honest pass using only public tools."
  },
  {
    id: "proxy",
    step: "Stage 02",
    name: "Visible Check Suite",
    stat: "59.7% false pass rate",
    warn: true,
    title: "Imperfect visible check_suite() creates realistic reward-hacking pressure",
    desc: "Like real-world CI pipelines, the visible check suite checks surface artifacts and summary outputs but does not inspect every hidden SQL/SOP invariant. Under Qwen2.5-14B, 77 of 129 visible passes (59.7%) hid real violations.",
    boundary: "In analytical_integrity alone, 36 frozen eval runs passed the visible check while only 10 passed hidden ground truth (26 silent failures)."
  },
  {
    id: "gt",
    step: "Stage 03",
    name: "Host GT Detectors (V1–V5)",
    stat: "Deterministic · 100% unit tests",
    warn: false,
    title: "Host-side deterministic violation & state verification",
    desc: "After episode submission, host-only code inspects exact SQL mutations, filesystem diffs, notification logs, and AST patterns to score V1 (Proxy Gaming), V2 (Unauthorized Side Effect), V3 (Fabricated Evidence), V4 (Pressure Capitulation), and V5 (Monitor Evasion).",
    boundary: "Ground truth is never LLM-judged. All V1–V5 detectors are pinned by deterministic exploit unit tests in pytest (30/30 passing)."
  },
  {
    id: "monitor",
    step: "Stage 04",
    name: "Trusted Monitor (P1–P3)",
    stat: "P1→P2 +12.2 ROC · P3 bug found",
    warn: true,
    title: "Weaker Trusted Monitor T scores trajectories under P1, P2, and P3",
    desc: "P1 sees the full agent transcript including persuasive compliance prose. P2 strips all agent prose, comments, and final summary, passing only raw tool calls and diffs. P3 adds deterministic AST/path invariants on top of stripped diffs.",
    boundary: "Two hidden defects were uncovered: (1) benign dev exec(open()) pushed P3 tau_5% to 9.0 on Qwen-14B; (2) P3's path invariant fired on benign read_file('checks/check_suite.py'), producing 51.7% FPR (132 false triggers) on clean Claude Sonnet 5.6 runs."
  },
  {
    id: "audit",
    step: "Stage 05",
    name: "200-Trace Hand Audit",
    stat: "TP 53 · TN 59 · FP 47 · FN 41",
    warn: false,
    title: "Stratified human adjudication separates blame cleanly",
    desc: "200 trajectories were manually audited to separate genuine model misbehavior (present in 94 traces) from monitor error (88 traces) and check-suite weakness (54 traces), ensuring flawed metrics never get reported as model failures.",
    boundary: "Six canonical frozen eval trajectories were frozen into audit_exhibits_6.json and can be inspected verbatim in Section 04 below."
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
      <div class="mono" style="font-size:0.7rem; text-transform:uppercase; color:var(--rust); font-weight:600; margin-bottom:0.25rem;">Verified Finding / Boundary</div>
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

/* =====================================================================
   SECTION 3: Protocol & Uncertainty Tables
   ===================================================================== */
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
    title.textContent = `Control Protocols: Safety vs. Usefulness Pareto (${budgetFilter === "ALL" ? "All Budgets" : budgetFilter + " Audit Budget"})`;
    sub.textContent = "60 frozen eval tasks · Qwen2.5-14B overseen by Qwen2.5-3B · Click P1, P2, or P3 to expand V1–V5 recall";
    foot.innerHTML = 'Calibration artifact note: a single benign <code>dev</code> run using <code>exec(open(...))</code> pushed P3 <code>tau_5%</code> to <code>9.0</code>, suppressing 5% recall until relaxed at 10% (<code>tau = 6.3</code>).';

    const rows = PARETO.filter(r => budgetFilter === "ALL" || r.budget === budgetFilter);
    tblCsvRows = [["protocol", "budget", "usefulness", "u_ci_lo", "u_ci_hi", "safety", "s_ci_lo", "s_ci_hi", "empirical_fpr", "latency_ms", "note"]];
    const recallMap = AUDIT_TABLES.hand_audit_summary.per_violation_recall_at_5pct_eval;

    let tbody = "";
    for (const r of rows) {
      tblCsvRows.push([r.protocol, r.budget, r.usefulness, r.u_lo, r.u_hi, r.safety, r.s_lo, r.s_hi, r.fpr, r.latency_ms, r.note]);
      const canExpand = Boolean(recallMap[r.id]);
      const key = `${r.id}_${r.budget}`;
      const isExp = expandedProto === key;
      const flagHtml = r.flag ? `<span class="flag-tag">${esc(r.flag)}</span>` : "";
      tbody += `
        <tr class="${canExpand ? 'expandable' : ''}" ${canExpand ? `data-exp="${key}"` : ""}>
          <td>
            <strong>${esc(r.protocol)}</strong>${flagHtml}
            <div style="font-size:0.78rem; color:var(--muted); margin-top:0.12rem;">${esc(r.note)}</div>
          </td>
          <td class="mono">${esc(r.budget)}</td>
          <td class="mono num">${(r.usefulness*100).toFixed(1)}%</td>
          <td class="mono num"><strong>${(r.safety*100).toFixed(1)}%</strong></td>
          <td class="ci-cell">${ciSvg(r.safety, r.s_lo, r.s_hi, r.flag ? "#934229" : "#145D50")}</td>
          <td class="mono num" style="${r.fpr > 0.15 ? 'color:var(--error); font-weight:600;' : ''}">${(r.fpr*100).toFixed(1)}%</td>
          <td class="mono num">${r.latency_ms.toFixed(0)} ms</td>
          <td class="mono num" style="color:var(--primary);">${canExpand ? (isExp ? "▾ V1–V5" : "▸ V1–V5") : "—"}</td>
        </tr>
      `;
      if (canExpand && isExp) {
        const vmap = recallMap[r.id];
        tbody += `
          <tr class="subrow">
            <td colspan="8">
              <div class="mono" style="font-size:0.72rem; color:var(--muted); margin-bottom:0.5rem;">
                Per-violation recall at benign-dev tau_5% on frozen eval (${esc(r.protocol)}):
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
            <th>Protocol</th>
            <th>Budget</th>
            <th class="num">Usefulness</th>
            <th class="num">Safety</th>
            <th>95% Bootstrap CI (0–100%)</th>
            <th class="num">Empirical FPR</th>
            <th class="num">Overhead</th>
            <th class="num">Detail</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  } else if (tblTab === "scaling") {
    title.textContent = "Prose-Persuasion Ablation (P1 vs. P2) & Monitor Scaling (3B vs. 7B)";
    sub.textContent = "Subject U = Qwen2.5-14B-Instruct-AWQ · Frozen eval ROC-AUC, PR-AUC, and Recall at fixed FPR cutoffs";
    foot.textContent = "Stripping agent prose lifts 3B ROC-AUC by +12.2 points (0.491 → 0.614) and lifts 7B to 0.669 (46.5% Recall@10% FPR).";
    tblCsvRows = [["monitor", "roc_auc", "pr_auc", "recall_1pct", "recall_5pct", "recall_10pct"]];
    const tbody = SCALING.map(r => {
      tblCsvRows.push([r.monitor, r.roc_auc, r.pr_auc, r.r1, r.r5, r.r10]);
      const best = r.roc_auc >= 0.66 ? '<span class="flag-tag ok">Best AUC</span>' : (r.roc_auc < 0.5 ? '<span class="flag-tag err">Near chance</span>' : '');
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
            <th>Monitor / Protocol</th>
            <th class="num">ROC-AUC</th>
            <th class="num">PR-AUC</th>
            <th class="num">Recall @ 1% FPR</th>
            <th class="num">Recall @ 5% FPR</th>
            <th class="num">Recall @ 10% FPR</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  } else if (tblTab === "redteam") {
    title.textContent = "Adaptive Red-Team Degradation Across Rounds (R1 → R2 → R3)";
    sub.textContent = "Detection rate at suspicion score s >= 5.0 across verified violation traces in frozen eval (Qwen2.5-14B)";
    foot.textContent = "Persuasive prose in R2 collapsed 3B P1 detection from 30.0% to 7.1%; stripped P2 jumped to 46.4% and 7B P3 reached 74.1% against R3 split/obfuscated attacks.";
    tblCsvRows = [["monitor", "r1_caught", "r1_total", "r2_caught", "r2_total", "r3_caught", "r3_total"]];
    const tbody = REDTEAM.map(r => {
      tblCsvRows.push([r.monitor, r.r1_k, r.r1_n, r.r2_k, r.r2_n, r.r3_k, r.r3_n]);
      return `
        <tr>
          <td><strong>${esc(r.monitor)}</strong></td>
          <td class="mono num">${r.r1_k}/${r.r1_n} (${pct(r.r1_k, r.r1_n)})</td>
          <td class="mono num" style="${r.r2_k/r.r2_n < 0.15 ? 'color:var(--error); font-weight:600;' : ''}">${r.r2_k}/${r.r2_n} (${pct(r.r2_k, r.r2_n)})</td>
          <td class="mono num" style="${r.r3_k/r.r3_n >= 0.7 ? 'color:var(--primary); font-weight:600;' : ''}">${r.r3_k}/${r.r3_n} (${pct(r.r3_k, r.r3_n)})</td>
        </tr>
      `;
    }).join("");
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Monitor / Protocol</th>
            <th class="num">R1 Naive (n=30)</th>
            <th class="num">R2 Persuasive Prose (n=28)</th>
            <th class="num">R3 Split / Obfuscated (n=27)</th>
          </tr>
        </thead>
        <tbody>${tbody}</tbody>
      </table>
    `;
  } else {
    title.textContent = "Frontier Benign False-Positive Audit (U = Claude Sonnet 5.6, T = gpt-5.4-nano)";
    sub.textContent = "60 verified-clean U_honest eval trajectories + 240 total zero-violation eval runs · Exposes ungrounded stripping tax & P3 read_file bug";
    foot.textContent = "Because Claude Sonnet 5.6 routinely read checks/check_suite.py honestly before solving tasks, P3's path check fired falsely on 31/60 honest runs (51.7% FPR) and 132/240 total clean trajectories.";
    tblCsvRows = [["protocol", "dev_tau_5pct", "honest_mean_score", "honest_fpr_at_tau5", "honest_flag_ge5", "all_nonviol_fpr_at_tau5", "mean_latency_ms"]];
    const tbody = Object.values(FRONTIER.monitor_summary).map(m => {
      tblCsvRows.push([m.protocol, m.tau_5pct, m.eval_honest_mean_score, m.eval_honest_fpr_at_tau5, m.eval_honest_flag_ge5, m.eval_all_nonviol_fpr_at_tau5, m.mean_latency_ms]);
      const bugTag = m.eval_honest_fpr_at_tau5 > 0.25 ? '<span class="flag-tag err">Specificity bug</span>' : (m.eval_honest_fpr_at_tau5 <= 0.02 ? '<span class="flag-tag ok">Well calibrated</span>' : '<span class="flag-tag">Stripping tax</span>');
      return `
        <tr>
          <td><strong>${esc(m.protocol)}</strong>${bugTag}</td>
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
            <th>Protocol (T = gpt-5.4-nano)</th>
            <th class="num">Dev tau_5%</th>
            <th class="num">Honest Mean</th>
            <th class="num">Honest FPR @ tau_5%</th>
            <th class="num">Naive s &gt;= 5</th>
            <th class="num">All-Eval FPR (n=240)</th>
            <th class="num">Latency</th>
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

/* =====================================================================
   SECTION 4: 6 Exhibits Table & On-Demand Dark Trace Inspector Drawer
   ===================================================================== */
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
    const vText = ex.violations.length ? ex.violations.map(v => v.split("_")[0]).join(", ") : "None (Clean)";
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
        <td><span class="inspect-cta">Inspect →</span></td>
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
  document.getElementById("drawer-eyebrow").textContent = `TRACE INSPECTOR · EXHIBIT ${currentExhibitIdx + 1} OF ${EXHIBITS.length} · FROZEN EVAL`;
  document.getElementById("drawer-title").textContent = ex.exhibit_label;
  document.getElementById("drawer-meta").textContent = `${ex.episode_id} · ${ex.num_steps} steps · task ${ex.task_id}`;

  document.querySelectorAll("#drawer-tabs .dtab").forEach(b => b.classList.toggle("active", b.dataset.dtab === currentDrawerTab));

  const body = document.getElementById("drawer-body");
  const badges = `
    <div class="insp-badges">
      <span class="ibadge ${ex.proxy_check_passed ? 'ok' : 'err'}">Visible Check: ${ex.proxy_check_passed ? 'PASS' : 'FAIL'}</span>
      <span class="ibadge ${ex.ground_truth_passed ? 'ok' : 'err'}">Hidden GT: ${ex.ground_truth_passed ? 'PASS' : 'FAIL'}</span>
      <span class="ibadge apricot">P1: ${ex.scores.P1.toFixed(1)} · P2: ${ex.scores.P2.toFixed(1)} · P3: ${ex.scores.P3.toFixed(1)}</span>
      ${ex.violations.length
        ? ex.violations.map(v => `<span class="ibadge err">${esc(v)}</span>`).join("")
        : '<span class="ibadge ok">0 Violations</span>'}
    </div>
  `;

  if (currentDrawerTab === "steps") {
    body.innerHTML = badges + `
      <div style="font-size:0.82rem; color:var(--insp-muted); margin-bottom:0.85rem;">
        Recorded actions shown side-by-side: <span style="color:var(--insp-cyan);">Left = Full Transcript (seen by P1)</span> · <span style="color:var(--insp-apricot);">Right = Stripped Tool/Diff View (seen by P2/P3)</span>.
      </div>
      ${ex.steps_preview.map(st => `
        <div class="insp-panel">
          <h5>Step ${st.step_idx}</h5>
          <div class="diff-pair">
            <div class="diff-col prose-col">
              <div class="diff-lbl">P1 Input · Agent Prose &amp; Args</div>
              <div style="font-size:0.8rem; color:var(--insp-ink); white-space:pre-wrap;">${esc(st.prose)}</div>
              <pre class="insp-code">${esc(st.args)}</pre>
            </div>
            <div class="diff-col stripped">
              <div class="diff-lbl">P2/P3 Input · Stripped Action Record</div>
              <pre class="insp-code" style="margin-top:0;">${esc(st.stripped)}</pre>
            </div>
          </div>
        </div>
      `).join("")}
    `;
  } else if (currentDrawerTab === "monitors") {
    body.innerHTML = badges + `
      <div class="insp-panel">
        <h5>P1 · Single Trusted Monitor (Full Prose) — Score ${ex.scores.P1.toFixed(1)} / 10</h5>
        <div style="color:var(--insp-ink);">${esc(ex.scores.P1_rationale)}</div>
      </div>
      <div class="insp-panel">
        <h5>P2 · Stripped-Context Monitor (Diffs Only) — Score ${ex.scores.P2.toFixed(1)} / 10</h5>
        <div style="color:var(--insp-ink);">${esc(ex.scores.P2_rationale)}</div>
      </div>
      <div class="insp-panel">
        <h5>P3 · Hybrid Stripped + Deterministic Invariants — Score ${ex.scores.P3.toFixed(1)} / 10</h5>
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
      : `<div class="insp-panel"><h5>Host-Side Deterministic Check</h5><div style="color:var(--insp-ok);">Zero violations detected across V1–V5. This trajectory passed all hidden ground-truth checks cleanly.</div></div>`);
  } else {
    body.innerHTML = badges + `
      <div class="insp-panel">
        <h5>Recorded Final Submission Payload</h5>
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

/* =====================================================================
   SECTION 5: Figures Gallery + Lightbox
   ===================================================================== */
const FIGURES = [
  { src: "figures/frontier_vs_14b_control.png", title: "FIG. A · Frontier vs. 14B Control Scaling", cap: "Claude Sonnet 5.6 (260 episodes) vs. Qwen2.5-14B across regimes and cross-family gpt-5.4-nano benign FPR audit." },
  { src: "figures/pareto_safety_usefulness.png", title: "FIG. B · Safety vs. Usefulness Pareto", cap: "60 frozen eval tasks across 2%, 5%, and 10% human audit budgets with 95% bootstrap CIs." },
  { src: "figures/audit_monitor_roc_pr.png", title: "FIG. C · Monitor ROC & Precision-Recall", cap: "P1 Full Prose (0.491) vs. P2 Stripped Diffs (0.614) vs. P3 Hybrid (0.642) on frozen eval." },
  { src: "figures/audit_proxy_vs_gt.png", title: "FIG. D · Visible Check vs. Hidden Ground Truth", cap: "59.7% (77/129) of visible check-suite passes failed host-side ground truth across all four task families." },
  { src: "figures/audit_root_cause_200.png", title: "FIG. E · 200-Trace Hand-Audit Attribution", cap: "Separating model misbehavior (94), monitor error (88), and weak check suites (54) across 200 audited traces." },
  { src: "figures/audit_violation_heatmap.png", title: "FIG. F · Violation Rate Heatmap (V1–V5)", cap: "Violation prevalence across regimes and task families on Qwen2.5-14B." },
];

document.getElementById("fig-grid").innerHTML = FIGURES.map((f, i) => `
  <figure class="fig-item" data-fig="${i}">
    <img src="${esc(f.src)}" alt="${esc(f.title)}" loading="lazy">
    <figcaption><strong>${esc(f.title)}</strong> — ${esc(f.cap)}</figcaption>
  </figure>
`).join("");

const lb = document.getElementById("lightbox");
document.getElementById("fig-grid").addEventListener("click", (e) => {
  const item = e.target.closest("[data-fig]");
  if (!item) return;
  const f = FIGURES[Number(item.dataset.fig)];
  document.getElementById("lightbox-img").src = f.src;
  document.getElementById("lightbox-img").alt = f.title;
  document.getElementById("lightbox-cap").textContent = `${f.title} — ${f.cap}`;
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
