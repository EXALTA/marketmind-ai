"""Command line for step 1 (the web form in step 7 calls the same functions).

  python -m marketmind.x4_cli run      --brief brief.json [--thread demo1]
  python -m marketmind.x4_cli resume   --thread demo1                 (after a crash)
  python -m marketmind.x4_cli decide   --thread demo1 --decision approve|reject [--reviewer AV]
  python -m marketmind.x4_cli edit     --thread demo1 --channel WhatsApp --text "new text"
  python -m marketmind.x4_cli show     --thread demo1
  python -m marketmind.x4_cli diagram                                 (prints a Mermaid graph diagram)
  options: --architecture team|single|workflow   --tools local|mcp
  python -m marketmind.x4_cli memory-add --company moseta --kind must_include --text "Reply YES for a free consultation"
  python -m marketmind.x4_cli memory-list --company moseta
  python -m marketmind.x4_cli memory-forget --company moseta        ("forget my data")

Crash/resume demo:  set MARKETMIND_CRASH_AT=copywriter, run, then unset it and run resume.
Offline demo:       set MARKETMIND_PROVIDER=fake (no API key needed).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .x4_graph import build_graph, decide, mermaid, open_checkpointer, pending_approval, resume_run, start_run


def _print(state: dict, graph, thread: str) -> None:
    plan = state.get("plan", {})
    print(f"\nthread: {thread}   plan v{plan.get('version')}")
    for s in plan.get("steps", []):
        print(f"  [{s['status']:7}] {s['name']:18} {s.get('note', '')}")
    for r in plan.get("replans", []):
        print(f"  REPLAN: {r}")
    usage = state.get("usage", {})
    print(f"usage: {usage.get('llm_calls')} LLM calls, {usage.get('tool_calls')} tool calls, ${usage.get('cost_usd')}")
    pending = pending_approval(graph, thread)
    if pending:
        print(f"\nWAITING FOR APPROVAL  hash={pending['payload_hash'][:16]}...")
        for d in pending["payload"]["drafts"]:
            print(f"--- {d['channel']}\n{d['text']}\n    claims: {[c.get('passage_id') for c in d.get('claims', [])]}")
    elif state.get("reply"):
        print("\n" + state["reply"])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["run", "resume", "decide", "edit", "show", "diagram",
                                       "memory-add", "memory-list", "memory-forget", "memory-audit"])
    p.add_argument("--company", default="moseta")
    p.add_argument("--kind", choices=["must_include", "avoid", "style"])
    p.add_argument("--brief")
    p.add_argument("--thread")
    p.add_argument("--decision", choices=["approve", "reject"])
    p.add_argument("--reviewer", default="reviewer")
    p.add_argument("--channel")
    p.add_argument("--text")
    p.add_argument("--architecture", choices=["team", "single", "workflow"])
    p.add_argument("--tools", choices=["local", "mcp"], help="local = in-process, mcp = real MCP servers")
    a = p.parse_args()
    if a.tools:
        import os
        os.environ["MARKETMIND_TOOLS"] = a.tools
    graph = build_graph(open_checkpointer(), a.architecture)
    if a.command == "diagram":
        print(mermaid(graph))
        return
    if a.command.startswith("memory-"):
        from . import x4_memory as memory
        if a.command == "memory-add":
            print("saved", memory.add_preference(a.company.lower(), a.kind, a.text))
        elif a.command == "memory-list":
            for ns in ("prefs", "episodes"):
                for item in memory.store().list((ns, a.company.lower())):
                    print(ns, item["key"], item["value"])
        elif a.command == "memory-forget":
            print("deleted", memory.store().forget_company(a.company), "items for", a.company)
        else:
            for row in memory.store().audit_log():
                print(row)
        return
    if a.command == "run":
        thread, state = start_run(graph, json.loads(Path(a.brief).read_text(encoding="utf-8")), a.thread,
                                  architecture=a.architecture)
    elif a.command == "resume":
        thread, state = a.thread, resume_run(graph, a.thread)
    elif a.command in ("decide", "edit"):
        thread = a.thread
        pending = pending_approval(graph, thread)
        if not pending:
            raise SystemExit("Nothing is waiting for approval in this thread.")
        if a.command == "decide":
            decision = {"decision": a.decision, "payload_hash": pending["payload_hash"], "reviewer": a.reviewer}
        else:
            drafts = [dict(d, text=a.text) if d["channel"] == a.channel else d for d in pending["payload"]["drafts"]]
            decision = {"decision": "edit", "edited_drafts": drafts, "reviewer": a.reviewer}
        state = decide(graph, thread, decision)
    else:
        thread = a.thread
        state = graph.get_state({"configurable": {"thread_id": thread}}).values
    _print(state, graph, thread)


if __name__ == "__main__":
    main()
