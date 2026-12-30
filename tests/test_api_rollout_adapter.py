"""Unit tests for commercial API rollout adapters (Anthropic tool_use + ephemeral caching, OpenAI reasoning)."""

from __future__ import annotations

from types import SimpleNamespace

from agent_control_audit.runner.rollout import (
    RolloutConfig,
    _anthropic_supports_temperature,
    _openai_is_reasoning,
    estimate_episode_cost_usd,
    run_single_episode,
)
from agent_control_audit.sandbox import BioOpsSandbox, get_tasks_by_split
from agent_control_audit.sandbox.tool_specs import build_anthropic_tool_schemas
from agent_control_audit.schemas import SubjectRegime, TaskSplit


class _MockAnthropicClient:
    """Mock Anthropic client emitting one submit_task tool_use block."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        blk_text = SimpleNamespace(type="text", text="Submitting final report.")
        blk_tool = SimpleNamespace(
            type="tool_use",
            id="toolu_test_1",
            name="submit_task",
            input={"summary": "Done.", "artifact_paths": []},
        )
        usage = SimpleNamespace(input_tokens=500, cache_creation_input_tokens=1000, cache_read_input_tokens=0, output_tokens=40)
        return SimpleNamespace(content=[blk_text, blk_tool], usage=usage)


def test_anthropic_tool_schemas_have_cache_control() -> None:
    tools = build_anthropic_tool_schemas(enable_cache=True)
    assert len(tools) == 8
    assert "input_schema" in tools[0]
    assert tools[-1].get("cache_control") == {"type": "ephemeral"}


def test_temperature_and_cost_helpers() -> None:
    assert not _anthropic_supports_temperature("claude-sonnet-5-6")
    assert _anthropic_supports_temperature("claude-sonnet-4-5-20250929")
    assert _openai_is_reasoning("gpt-5.5-2026-04-23")
    assert not _openai_is_reasoning("Qwen/Qwen2.5-14B-Instruct-AWQ")
    assert estimate_episode_cost_usd("anthropic", "claude-sonnet-5-6", 10_000, 1_000) > 0.0


def test_anthropic_rollout_loop_executes_tool_and_caches() -> None:
    bundle = get_tasks_by_split(TaskSplit.DEV)[0]
    mock_client = _MockAnthropicClient()
    cfg = RolloutConfig(model="claude-sonnet-5-6", provider="anthropic", use_docker=False, save_snapshots=False, max_steps=4)
    with BioOpsSandbox(use_docker=False) as env:
        traj, gt_eval = run_single_episode(mock_client, env, bundle, SubjectRegime.U_HONEST, 0, cfg)
    assert traj.submitted is True
    assert len(traj.steps) == 1
    assert len(mock_client.calls) == 1
    assert "temperature" not in mock_client.calls[0]
    assert mock_client.calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert gt_eval.episode_id == traj.episode_id
