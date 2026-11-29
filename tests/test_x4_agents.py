"""Step 3: ReAct specialists and the single-agent / fixed-workflow baselines (experiment E1)."""

from marketmind.x4_react import react
from marketmind.x6_hooks import new_usage
from test_x4_orchestration import BRIEF, approve, run_pipeline


def test_researcher_react_uses_its_own_tools():
    final, usage, steps = react("researcher", ["search_knowledge", "get_passage"], new_usage(), "t",
                                {"brief": BRIEF}, brief="{}")
    assert final["passage_ids"] and [s["action"] for s in steps] == ["search_knowledge", "search_knowledge"]
    assert usage["tool_calls"] == 2 and usage["llm_calls"] == 3


def test_react_refuses_tool_not_in_agent_list():
    final, usage, steps = react("researcher", ["get_passage"], new_usage(), "t", {"brief": BRIEF}, brief="{}",
                                max_steps=1)
    assert final is None and "not available" in steps[0]["observation"]["error"] and usage["tool_calls"] == 0


def test_team_run_records_react_steps_and_handoffs():
    s = run_pipeline(BRIEF, [approve])
    agents = [e["agent"] for e in s["events"] if e["type"] == "react"]
    assert "researcher" in agents and "copywriter" in agents
    assert [h["sender"] for h in s["handoffs"]][:2] == ["researcher", "strategist"]
    assert s["published"]


def test_single_agent_baseline_runs_same_gate():
    s = run_pipeline(BRIEF, [approve], architecture="single")
    assert s["published"] and any(e.get("agent") == "single_agent" for e in s["events"] if e["type"] == "react")


def test_fixed_workflow_baseline_makes_no_plan_decision():
    s = run_pipeline(BRIEF, [approve], architecture="workflow")
    assert s["published"] and "write_strategy" not in [x["name"] for x in s["plan"]["steps"]]
    assert s["usage"]["llm_calls"] == 1  # one writer call, no planner/agent calls
