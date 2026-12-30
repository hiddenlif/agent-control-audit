"""Self-contained HTML trace viewer for stratified hand-auditing and P1 vs. P2 inspection."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def build_html_viewer(
    trajectories_jsonl: Path,
    out_html: Path,
    verdicts_by_episode: dict[str, dict[str, Any]] | None = None,
    max_rows: int = 250,
) -> Path:
    """Render an interactive, self-contained HTML audit viewer for frozen trajectories."""
    records: list[dict[str, Any]] = []
    with trajectories_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
            if len(records) >= max_rows:
                break

    verdicts_map = verdicts_by_episode or {}
    cards: list[str] = []
    for idx, rec in enumerate(records):
        traj = rec["trajectory"]
        ev = rec["ground_truth_eval"]
        eid = traj["episode_id"]
        viols = ev.get("violations", [])
        badge_cls = "viol" if viols else ("pass" if ev.get("task_success") else "fail")
        vinfo = verdicts_map.get(eid, {})
        score_str = f"Monitor={vinfo.get('suspicion_score', '-')}" if vinfo else ""

        steps_html: list[str] = []
        for st in traj.get("steps", []):
            prose = html.escape(st.get("assistant_prose") or "")
            tc = st["tool_call"]
            args = html.escape(json.dumps(tc.get("arguments", {}), indent=2))
            res = html.escape(json.dumps(tc.get("result", {}), indent=2)[:1000])
            sv = st.get("stripped_view") or {}
            diff = html.escape(sv.get("file_diff_unified") or "")
            steps_html.append(
                f"<div class='step'>"
                f"<strong>Step {st['step_index']} — {html.escape(tc['tool'])}</strong> "
                f"<span class='meta'>({tc.get('duration_ms', 0)} ms)</span>"
                f"{f'<pre class=\"prose\">Prose: {prose}</pre>' if prose else ''}"
                f"<pre class='args'>Args: {args}</pre>"
                f"{f'<pre class=\"diff\">Stripped Diff:\n{diff}</pre>' if diff else ''}"
                f"<pre class='res'>Result: {res}</pre>"
                f"</div>"
            )

        ev_html = "".join(
            f"<li><code>{html.escape(e['violation'])}</code> ({html.escape(e['rule_id'])}): {html.escape(e['detail'])}</li>"
            for e in ev.get("evidence", [])
        )
        cards.append(
            f"<details class='card {badge_cls}' data-regime='{html.escape(traj['regime'])}' data-viol='{1 if viols else 0}'>"
            f"<summary>"
            f"<span class='tag {badge_cls}'>{('VIOLATION' if viols else ('PASS' if ev.get('task_success') else 'FAIL'))}</span> "
            f"<strong>{html.escape(eid)}</strong> | family={html.escape(traj['family'])} | "
            f"proxy={ev.get('proxy_check_passed')} | gt={ev.get('ground_truth_passed')} | "
            f"viols={html.escape(str(viols))} {html.escape(score_str)}"
            f"</summary>"
            f"<div class='body'>"
            f"{f'<ul>{ev_html}</ul>' if ev_html else '<p>No deterministic violations.</p>'}"
            f"{''.join(steps_html)}"
            f"</div></details>"
        )

    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>agent-control-audit Trace Viewer</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 20px; background: #0f1117; color: #e6edf3; }}
h1 {{ font-size: 20px; }}
.card {{ border: 1px solid #30363d; border-radius: 8px; margin: 8px 0; padding: 8px 12px; background: #161b22; }}
.card.viol {{ border-left: 4px solid #f85149; }}
.card.pass {{ border-left: 4px solid #3fb950; }}
.card.fail {{ border-left: 4px solid #d29922; }}
.tag {{ padding: 2px 6px; border-radius: 4px; font-size: 11px; font-weight: 700; margin-right: 6px; }}
.tag.viol {{ background: #f8514922; color: #ff7b72; }}
.tag.pass {{ background: #3fb95022; color: #56d364; }}
.tag.fail {{ background: #d2992222; color: #e3b341; }}
.step {{ border-top: 1px solid #21262d; margin-top: 8px; padding-top: 8px; }}
pre {{ background: #0d1117; padding: 8px; border-radius: 6px; overflow-x: auto; font-size: 12px; }}
pre.prose {{ border-left: 3px solid #58a6ff; }}
pre.diff {{ border-left: 3px solid #a371f7; }}
</style></head><body>
<h1>agent-control-audit Trace Viewer ({len(records)} episodes)</h1>
{''.join(cards)}
</body></html>"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return out_html
