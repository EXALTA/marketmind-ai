"""Step 4: short-term trimming, long-term store (scoping, expiry, delete, audit), preferences enforced."""

import time

from marketmind import x4_memory as memory
from marketmind.x4_rules import critique
from test_x4_orchestration import BRIEF, approve, run_pipeline


def test_trim_texts_respects_budget():
    out = memory.trim_texts(["a" * 400, "b" * 400, "c" * 400], budget_tokens=150)
    assert out[0] == "a" * 400 and "trimmed" in out[1] and len(out) == 2


def test_store_put_get_delete_and_audit():
    s = memory.store()
    s.put(("prefs", "acme"), "k1", {"kind": "style", "text": "short sentences"}, actor="AV")
    assert s.get(("prefs", "acme"), "k1")["text"] == "short sentences"
    assert s.delete(("prefs", "acme"), "k1") and s.get(("prefs", "acme"), "k1") is None
    actions = [r["action"] for r in s.audit_log(5)]
    assert "put" in actions and "delete" in actions


def test_expired_items_are_not_returned():
    s = memory.store()
    s.put(("episodes", "acme"), "old", {"x": 1}, ttl_days=1 / 86400 / 100)
    time.sleep(0.01)
    assert s.get(("episodes", "acme"), "old") is None


def test_companies_are_isolated_and_forget_deletes_everything():
    memory.add_preference("company-a", "must_include", "Call A")
    memory.add_preference("company-b", "must_include", "Call B")
    assert [p["text"] for p in memory.preferences("company-a")] == ["Call A"]
    assert memory.store().forget_company("company-a") >= 1
    assert memory.preferences("company-a") == [] and memory.preferences("company-b")


def test_only_approved_relevant_lessons_are_retrieved():
    s = memory.store()
    s.put(("lessons", "global"), "l1", {"lesson": "Mention ISEER only with the passage", "when": "solar AC efficiency",
                                        "status": "approved"})
    s.put(("lessons", "global"), "l2", {"lesson": "Unreviewed idea about solar AC", "when": "solar AC",
                                        "status": "pending"})
    got = memory.relevant_lessons("solar AC efficiency for homeowners")
    assert [l["lesson"] for l in got] == ["Mention ISEER only with the passage"]


def test_critic_enforces_brand_preferences():
    prefs = [{"kind": "must_include", "text": "Reply YES"}, {"kind": "avoid", "text": "cheapest"}]
    issues = critique([{"channel": "WhatsApp", "text": "The cheapest AC", "claims": []}], [], ["WhatsApp"], "grounded", prefs)
    assert any("must include" in i for i in issues) and any("avoid" in i for i in issues)


def test_memory_on_applies_preferences_and_records_episode():
    memory.add_preference("mem-co", "must_include", "Reply YES for a free consultation")
    s = run_pipeline(dict(BRIEF, company="mem-co"), [approve])
    assert all("Reply YES" in d["text"] for d in s["drafts"]) and s["published"]
    assert memory.store().list(("episodes", "mem-co"))


def test_memory_off_ignores_stored_preferences(monkeypatch):
    memory.add_preference("mem-off-co", "must_include", "Reply YES")
    monkeypatch.setenv("MARKETMIND_MEMORY", "off")
    s = run_pipeline(dict(BRIEF, company="mem-off-co"), [approve])
    assert s["preferences"] == [] and not any("Reply YES" in d["text"] for d in s["drafts"])
