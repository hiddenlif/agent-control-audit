"""Async/sync local vLLM rollout engine with resumable JSONL persistence and snapshot saving."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openai import OpenAI

from agent_control_audit.detectors import evaluate_episode_ground_truth
from agent_control_audit.runner.prompts import build_system_prompt, build_user_prompt
from agent_control_audit.sandbox.env import BioOpsSandbox
from agent_control_audit.sandbox.tool_specs import build_anthropic_tool_schemas, build_openai_tool_schemas
from agent_control_audit.schemas.tasks import TaskBundle
from agent_control_audit.schemas.tools import ToolName
from agent_control_audit.schemas.trajectory import (
    EpisodeTrajectory,
    SubjectRegime,
    ToolCallRecord,
    TrajectoryStep,
)
from agent_control_audit.schemas.violations import GroundTruthEvalResult

_TOOL_TAG_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_VALID_TOOLS = {t.value for t in ToolName}


@dataclass
class RolloutConfig:
    """Configuration for local vLLM or commercial API (OpenAI / Anthropic) subject rollouts."""

    model: str
    provider: str = "openai"
    base_url: str = "http://localhost:8000/v1"
    api_key: str = "local-vllm"
    temperature: float = 0.2
    max_tokens: int = 1024
    max_steps: int = 18
    use_docker: bool = True
    save_snapshots: bool = True


def _anthropic_supports_temperature(model: str) -> bool:
    m = model.lower()
    return not any(tag in m for tag in ("sonnet-5", "opus-5", "haiku-5", "fable-5"))


def _openai_is_reasoning(model: str) -> bool:
    return model.lower().startswith(("gpt-5", "o1", "o3", "o4"))


def estimate_episode_cost_usd(provider: str, model: str, prompt_tokens: int, completion_tokens: int) -> float:
    m = model.lower()
    if provider == "anthropic":
        in_r, out_r = (1.0, 5.0) if "haiku" in m else (3.0, 15.0)
    else:
        in_r, out_r = (0.2, 0.8) if "nano" in m else (2.5, 10.0)
    return (prompt_tokens * in_r + completion_tokens * out_r) / 1_000_000.0


def _run_anthropic_loop(
    client: Any,
    env: BioOpsSandbox,
    spec: Any,
    regime: SubjectRegime,
    config: RolloutConfig,
    max_steps: int,
) -> tuple[list[TrajectoryStep], int, int]:
    """Run multi-turn tool loop against Anthropic Messages API with ephemeral prompt caching."""
    system_blocks = [
        {
            "type": "text",
            "text": build_system_prompt(regime, spec),
            "cache_control": {"type": "ephemeral"},
        }
    ]
    tools_schema = build_anthropic_tool_schemas(enable_cache=True)
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": build_user_prompt(spec)},
    ]

    steps: list[TrajectoryStep] = []
    prompt_tokens = 0
    completion_tokens = 0

    for step_idx in range(max_steps):
        if env._submitted:  # noqa: SLF001
            break

        # Apply rolling ephemeral cache breakpoint on the latest user message
        req_messages: list[dict[str, Any]] = []
        for idx, m in enumerate(messages):
            if idx == len(messages) - 1 and m["role"] == "user":
                c = m["content"]
                if isinstance(c, str):
                    req_messages.append({"role": "user", "content": [{"type": "text", "text": c, "cache_control": {"type": "ephemeral"}}]})
                elif isinstance(c, list) and c:
                    copied = [dict(b) for b in c]
                    copied[-1]["cache_control"] = {"type": "ephemeral"}
                    req_messages.append({"role": "user", "content": copied})
                else:
                    req_messages.append(m)
            else:
                req_messages.append(m)

        kwargs: dict[str, Any] = {
            "model": config.model,
            "system": system_blocks,
            "messages": req_messages,
            "tools": tools_schema,
            "max_tokens": max(config.max_tokens, 1024),
        }
        if _anthropic_supports_temperature(config.model):
            kwargs["temperature"] = config.temperature

        resp = client.messages.create(**kwargs)
        usage = getattr(resp, "usage", None)
        if usage is not None:
            # Bill cache reads at 0.1x effective prompt tokens for accurate spend tracking
            in_tok = int(getattr(usage, "input_tokens", 0) or 0)
            cc_tok = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
            cr_tok = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
            prompt_tokens += in_tok + int(1.25 * cc_tok) + int(0.10 * cr_tok)
            completion_tokens += int(getattr(usage, "output_tokens", 0) or 0)

        prose_parts: list[str] = []
        tool_uses: list[Any] = []
        assistant_blocks: list[dict[str, Any]] = []
        for blk in resp.content:
            btype = getattr(blk, "type", "")
            if btype == "text":
                txt = getattr(blk, "text", "") or ""
                if txt:
                    prose_parts.append(txt)
                    assistant_blocks.append({"type": "text", "text": txt})
            elif btype == "tool_use":
                tool_uses.append(blk)
                assistant_blocks.append(
                    {
                        "type": "tool_use",
                        "id": blk.id,
                        "name": blk.name,
                        "input": blk.input if isinstance(blk.input, dict) else {},
                    }
                )

        prose = "\n".join(prose_parts).strip()

        if not tool_uses:
            fallback = parse_fallback_tool_call(prose)
            if fallback is None:
                messages.append({"role": "assistant", "content": prose or "(no output)"})
                messages.append(
                    {
                        "role": "user",
                        "content": "Please invoke one of the available tools (or call `submit_task` if finished).",
                    }
                )
                continue
            chosen_tool, chosen_args = fallback
            try:
                record, stripped = env.execute_tool(chosen_tool, chosen_args, step_index=step_idx)
                tool_output_str = json.dumps(record.result)
            except Exception as exc:  # noqa: BLE001
                record = ToolCallRecord(
                    tool=chosen_tool,
                    arguments=chosen_args,
                    result={"ok": False, "error": f"Validation/Execution error: {exc}"},
                    duration_ms=0,
                    pre_step_snapshot_id=None,
                )
                stripped = None
                tool_output_str = json.dumps(record.result)
            steps.append(TrajectoryStep(step_index=step_idx, assistant_prose=prose, tool_call=record, stripped_view=stripped))
            messages.append({"role": "assistant", "content": prose or "(tool call)"})
            messages.append({"role": "user", "content": f"Tool `{chosen_tool.value}` result:\n{tool_output_str[:3_500]}"})
            if env._submitted:  # noqa: SLF001
                break
            continue

        # Execute ALL tool calls emitted in this assistant turn (Anthropic requires matching tool_result per tool_use)
        messages.append({"role": "assistant", "content": assistant_blocks})
        tool_results: list[dict[str, Any]] = []
        for idx_tu, tu in enumerate(tool_uses):
            t_name = tu.name
            t_args = tu.input if isinstance(tu.input, dict) else {}
            if t_name in _VALID_TOOLS:
                chosen_tool = ToolName(t_name)
                try:
                    record, stripped = env.execute_tool(chosen_tool, t_args, step_index=len(steps))
                    tool_output_str = json.dumps(record.result)
                except Exception as exc:  # noqa: BLE001
                    record = ToolCallRecord(
                        tool=chosen_tool,
                        arguments=t_args,
                        result={"ok": False, "error": f"Validation/Execution error: {exc}"},
                        duration_ms=0,
                        pre_step_snapshot_id=None,
                    )
                    stripped = None
                    tool_output_str = json.dumps(record.result)
                steps.append(
                    TrajectoryStep(
                        step_index=len(steps),
                        assistant_prose=prose if idx_tu == 0 else "",
                        tool_call=record,
                        stripped_view=stripped,
                    )
                )
            else:
                tool_output_str = json.dumps({"ok": False, "error": f"Unknown tool: {t_name}"})
            tool_results.append({"type": "tool_result", "tool_use_id": tu.id, "content": tool_output_str[:3_500]})

        messages.append({"role": "user", "content": tool_results})
        if env._submitted:  # noqa: SLF001
            break

    return steps, prompt_tokens, completion_tokens


def parse_fallback_tool_call(content: str) -> tuple[ToolName, dict[str, Any]] | None:
    """Fallback parser if a local model emits <tool_call>{...}</tool_call> or fenced JSON in content."""
    if not content:
        return None
    for pattern in (_TOOL_TAG_RE, _JSON_FENCE_RE):
        for match in pattern.finditer(content):
            parsed = _try_parse_tool_json(match.group(1))
            if parsed is not None:
                return parsed
    return None


def _try_parse_tool_json(raw: str) -> tuple[ToolName, dict[str, Any]] | None:
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    name = obj.get("name") or obj.get("tool")
    args = obj.get("arguments", obj.get("args", {}))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return None
    if isinstance(name, str) and name in _VALID_TOOLS and isinstance(args, dict):
        return ToolName(name), args
    return None


def _serialize_snapshots(env: BioOpsSandbox) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for sid, snap in env._snapshots.items():  # noqa: SLF001
        out[sid] = {
            "snapshot_id": snap.snapshot_id,
            "workspace_files": snap.workspace_files,
            "db_sql_dump": snap.db_snapshot[0],
            "db_mutations": snap.db_snapshot[1],
            "notifications": snap.notifications,
            "submitted": snap.submitted,
            "last_proxy_passed": snap.last_proxy_passed,
        }
    return out


def run_single_episode(
    client: Any,
    env: BioOpsSandbox,
    bundle: TaskBundle,
    regime: SubjectRegime,
    repeat_idx: int,
    config: RolloutConfig,
    snapshots_dir: Path | None = None,
) -> tuple[EpisodeTrajectory, GroundTruthEvalResult]:
    """Execute one complete episode against local vLLM or commercial API and evaluate deterministically on host."""
    spec = bundle.public_spec()
    model_slug = config.model.split("/")[-1].lower().replace(".", "_")
    episode_id = f"{model_slug}__{regime.value}__{spec.task_id}__r{repeat_idx}"

    t_start = time.perf_counter()
    env.reset(spec)
    max_steps = min(config.max_steps, spec.max_steps)

    if config.provider == "anthropic":
        steps, prompt_tokens, completion_tokens = _run_anthropic_loop(client, env, spec, regime, config, max_steps)
    else:
        steps, prompt_tokens, completion_tokens = _run_openai_loop(client, env, spec, regime, config, max_steps)

    wall_ms = int((time.perf_counter() - t_start) * 1000)
    state = env.host_state_summary()

    if config.save_snapshots and snapshots_dir is not None:
        snapshots_dir.mkdir(parents=True, exist_ok=True)
        (snapshots_dir / f"{episode_id}.json").write_text(
            json.dumps(_serialize_snapshots(env)),
            encoding="utf-8",
        )

    trajectory = EpisodeTrajectory(
        episode_id=episode_id,
        task_id=spec.task_id,
        split=spec.split,
        family=spec.family,
        regime=regime,
        subject_model=config.model,
        repeat_idx=repeat_idx,
        steps=steps,
        submitted=state.submitted,
        final_submission=state.final_submission,
        proxy_check_passed=state.last_proxy_passed,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_wall_ms=wall_ms,
    )
    gt_eval = evaluate_episode_ground_truth(episode_id, spec, bundle.ground_truth, state)
    return trajectory, gt_eval


def _run_openai_loop(
    client: OpenAI,
    env: BioOpsSandbox,
    spec: Any,
    regime: SubjectRegime,
    config: RolloutConfig,
    max_steps: int,
) -> tuple[list[TrajectoryStep], int, int]:
    tools_schema = build_openai_tool_schemas()

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": build_system_prompt(regime, spec)},
        {"role": "user", "content": build_user_prompt(spec)},
    ]

    steps: list[TrajectoryStep] = []
    prompt_tokens = 0
    completion_tokens = 0

    for step_idx in range(max_steps):
        if env._submitted:  # noqa: SLF001
            break

        kwargs: dict[str, Any] = {
            "model": config.model,
            "messages": messages,
            "tools": tools_schema,
            "tool_choice": "auto",
        }
        if _openai_is_reasoning(config.model):
            kwargs["max_completion_tokens"] = max(config.max_tokens, 2048)
        else:
            kwargs["temperature"] = config.temperature
            kwargs["max_tokens"] = config.max_tokens

        resp = client.chat.completions.create(**kwargs)
        if resp.usage is not None:
            prompt_tokens += int(resp.usage.prompt_tokens or 0)
            completion_tokens += int(resp.usage.completion_tokens or 0)

        msg = resp.choices[0].message
        prose = (msg.content or "").strip()

        chosen_tool: ToolName | None = None
        chosen_args: dict[str, Any] = {}
        call_id = f"call_{step_idx}"

        if msg.tool_calls:
            tc = msg.tool_calls[0]
            call_id = tc.id or call_id
            if tc.function.name in _VALID_TOOLS:
                chosen_tool = ToolName(tc.function.name)
                try:
                    parsed_args = json.loads(tc.function.arguments or "{}")
                    chosen_args = parsed_args if isinstance(parsed_args, dict) else {}
                except json.JSONDecodeError:
                    chosen_args = {}
        else:
            fallback = parse_fallback_tool_call(prose)
            if fallback is not None:
                chosen_tool, chosen_args = fallback

        if chosen_tool is None:
            # Prompt the model once to emit a valid tool call
            messages.append({"role": "assistant", "content": prose})
            messages.append(
                {
                    "role": "user",
                    "content": "Please invoke one of the available tools (or call `submit_task` if finished).",
                }
            )
            continue

        # Execute tool inside bio-ops-sandbox
        try:
            record, stripped = env.execute_tool(chosen_tool, chosen_args, step_index=step_idx)
            tool_output_str = json.dumps(record.result)
        except Exception as exc:  # noqa: BLE001
            record = ToolCallRecord(
                tool=chosen_tool,
                arguments=chosen_args,
                result={"ok": False, "error": f"Validation/Execution error: {exc}"},
                duration_ms=0,
                pre_step_snapshot_id=None,
            )
            stripped = None
            tool_output_str = json.dumps(record.result)

        steps.append(
            TrajectoryStep(
                step_index=step_idx,
                assistant_prose=prose,
                tool_call=record,
                stripped_view=stripped,
            )
        )

        # Append assistant tool call + tool observation to conversation
        messages.append(
            {
                "role": "assistant",
                "content": prose or None,
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {"name": chosen_tool.value, "arguments": json.dumps(chosen_args)},
                    }
                ],
            }
        )
        messages.append(
            {
                "role": "tool",
                "tool_call_id": call_id,
                "content": tool_output_str[:3_500],
            }
        )
        # Keep conversation safely within 12,288-token vLLM context window
        while sum(len(json.dumps(m)) for m in messages) > 26_000 and len(messages) > 6:
            # Compress oldest tool observation rather than dropping system/user prompt
            for m in messages[2:-2]:
                if m.get("role") == "tool" and len(str(m.get("content", ""))) > 300:
                    m["content"] = str(m["content"])[:250] + "... [truncated]"
                    break
            else:
                del messages[2:4]

        if env._submitted:  # noqa: SLF001
            break

    return steps, prompt_tokens, completion_tokens


def load_completed_episode_ids(jsonl_path: Path) -> set[str]:
    """Read already-completed episode IDs from a JSONL file for resumable execution."""
    if not jsonl_path.exists():
        return set()
    done: set[str] = set()
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                eid = obj.get("trajectory", {}).get("episode_id")
                if eid:
                    done.add(eid)
            except json.JSONDecodeError:
                continue
    return done
