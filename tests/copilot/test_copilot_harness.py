from sigforge.application.copilot.harness import (
    CIRCUIT_BREAKER_THRESHOLD,
    ContractFail,
    FailureTracker,
    FinalAnswer,
    ToolCall,
    describe_confirmation,
    mask_args,
    parse_action,
)
from sigforge.application.copilot.tools import build_tool_registry


def test_plain_json_tool_call():
    r = parse_action('{"action":"tool","tool":"list_drafts","args":{"limit":3}}')
    assert r == ToolCall("list_drafts", {"limit": 3})


def test_tool_call_missing_args_defaults_empty():
    assert parse_action('{"action":"tool","tool":"list_hypotheses"}') == ToolCall("list_hypotheses", {})


def test_fenced_block():
    raw = 'ok\n```json\n{"action":"tool","tool":"list_drafts","args":{}}\n```'
    assert parse_action(raw) == ToolCall("list_drafts", {})


def test_prose_then_final():
    assert parse_action('Done. {"action":"final","answer":"hi"} bye') == FinalAnswer("hi")


def test_nested_braces_in_answer_string():
    raw = '{"action":"final","answer":"use {x} and \\"}\\" ok"}'
    assert parse_action(raw) == FinalAnswer('use {x} and "}" ok')


def test_skips_unparseable_object_and_finds_next():
    raw = '{not json} {"action":"final","answer":"a"}'
    assert parse_action(raw) == FinalAnswer("a")


def test_missing_tool_fails():
    r = parse_action('{"action":"tool"}')
    assert isinstance(r, ContractFail) and r.reason == "missing tool"


def test_no_json_fails():
    r = parse_action("no json")
    assert isinstance(r, ContractFail) and r.reason == "no json object"


def test_unknown_action_and_bad_shapes():
    assert parse_action('{"action":"x"}') == ContractFail("unknown action")
    assert isinstance(parse_action('{"action":"final"}'), ContractFail)
    assert isinstance(parse_action('{"action":"tool","tool":"a","args":[1]}'), ContractFail)


def test_deep_nesting_never_raises():
    assert isinstance(parse_action("[" * 5000 + "{" * 5000), ContractFail)
    deep = '{"a":' * 3000 + "1" + "}" * 3000
    assert isinstance(parse_action(deep), ContractFail)


def test_failure_tracker_trips_on_consecutive_infra():
    t = FailureTracker()
    assert CIRCUIT_BREAKER_THRESHOLD == 5
    for _ in range(4):
        t.record("a", "infra_error")
    assert not t.tripped("a")
    t.record("a", "infra_error")
    assert t.tripped("a")
    assert not t.tripped("b")


def test_failure_tracker_resets_on_ok():
    t = FailureTracker()
    for _ in range(4):
        t.record("a", "infra_error")
    t.record("a", "ok")
    for _ in range(4):
        t.record("a", "infra_error")
    assert not t.tripped("a")


def test_domain_error_never_trips():
    t = FailureTracker()
    for _ in range(20):
        t.record("a", "domain_error")
    assert not t.tripped("a")


def test_mask_args():
    assert mask_args({"api_key": "x", "symbols": ["BTC"], "Token": "t"}) == {
        "api_key": "***", "symbols": ["BTC"], "Token": "***"}


def test_describe_confirmation_draft():
    tool = build_tool_registry()["draft_hypotheses"]
    text = describe_confirmation(tool, {"symbols": ["BTC/USDT"], "budget": 3, "api_key": "sek"})
    assert "将生成最多 3 条假设草稿（PENDING），不会写入 Lifecycle Ledger，审批仍需 sf alpha approve。" in text
    assert "draft_hypotheses" in text and "draft_write" in text
    assert "sek" not in text and "***" in text
    default = describe_confirmation(tool, {"symbols": ["BTC/USDT"]})
    assert "最多 5 条" in default
