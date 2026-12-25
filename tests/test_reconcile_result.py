"""Tests for the reconcile result's summary and line (BR-DEPLOY-026).

The probe's one real request goes through `reconcile_result._probe_once`, which every test here
replaces, so nothing leaves the machine.
"""

from __future__ import annotations

import json
import time

from cairn import reconcile_result
from cairn.reconcile_result import ReconcileResult, Sample, summarize


def _samples(pattern, *, every=0.5, seconds=0.1):
    """One sample per character: '.' answered, 'x' failed, *every* seconds apart."""
    return [
        Sample(started=i * every, ok=mark == ".", seconds=seconds) for i, mark in enumerate(pattern)
    ]


def test_an_undisturbed_pass_has_no_outage():
    summary = summarize(_samples("....."))

    assert summary["requests"] == 5
    assert summary["failed"] == 0
    assert summary["longest_outage_s"] == 0
    assert summary["p50_ms"] == summary["p95_ms"] == summary["max_ms"] == 100


def test_the_longest_outage_runs_to_the_next_answer():
    """BR-DEPLOY-026: from the first failure in a run to the next answered request."""
    summary = summarize(_samples("..xx...xxxx.."))

    assert summary["failed"] == 6
    assert summary["longest_outage_s"] == 2.0


def test_an_outage_still_running_at_the_end_is_counted():
    summary = summarize(_samples("..xxx", seconds=0.2))

    assert summary["longest_outage_s"] == 1.2


def test_response_times_count_answered_requests_only():
    samples = [
        Sample(started=0, ok=True, seconds=0.1),
        Sample(started=1, ok=False, seconds=10.0),
        Sample(started=11, ok=True, seconds=0.3),
    ]

    summary = summarize(samples)

    assert summary["max_ms"] == 300
    assert summary["p95_ms"] == 300


def test_nothing_probed_summarizes_to_zeroes():
    assert summarize([]) == {
        "requests": 0,
        "failed": 0,
        "p50_ms": 0,
        "p95_ms": 0,
        "max_ms": 0,
        "longest_outage_s": 0,
    }


def test_the_reconcile_result_is_one_line_of_json_behind_its_marker():
    result = ReconcileResult(environment="staging", replaced="sha256:old", enabled="sha256:new")
    result.strategy = "hot-swap"
    result.tables = ["tabItem"]
    result.steps = {"migrate": 41.2}

    line = result.line()

    assert "\n" not in line
    assert line.startswith("reconcile result {")
    payload = json.loads(line.removeprefix("reconcile result "))
    assert payload["migrate"] == {
        "tables_touched": 1,
        "tables": ["tabItem"],
    }
    assert payload["from"] == "sha256:old"


def test_a_pass_with_no_table_list_has_no_migrate_block():
    result = ReconcileResult(environment="staging", steps={"pull": 3.0})

    assert "migrate" not in result.as_dict()


def test_a_long_table_list_is_cut_but_counted():
    result = ReconcileResult(tables=[f"tab{i:03}" for i in range(80)])

    migrate = result.as_dict()["migrate"]

    assert migrate["tables_touched"] == 80
    assert len(migrate["tables"]) == reconcile_result.MAX_TABLES


def test_a_failure_keeps_only_its_first_line():
    result = ReconcileResult()

    result.failed(RuntimeError("bench migrate failed\nTraceback (most recent call last):"))

    assert result.outcome == "failed"
    assert result.error == "bench migrate failed"


def test_steps_add_up_under_one_name():
    result = ReconcileResult()

    with result.step("stop_old"):
        pass
    with result.step("stop_old"):
        pass

    assert list(result.steps) == ["stop_old"]


def test_touched_tables_must_be_a_list_of_names():
    assert reconcile_result.parse_tables('["tabB", "tabA"]') == ["tabA", "tabB"]
    assert reconcile_result.parse_tables("not json") is None
    assert reconcile_result.parse_tables('{"tabA": 1}') is None
    assert reconcile_result.parse_tables(None) is None


def test_frappes_list_is_kept_as_written_because_a_fragment_can_be_a_real_table():
    """Seen on a local ERPNext 16 site: `tabHas` beside `tabHas Role`, but `tabWorkspace` is
    both a real table and the first word of `tabWorkspace Chart`."""
    text = '["tabWorkspace Chart", "tabWorkspace", "tabHas", "tabHas Role", "tabHas"]'

    assert reconcile_result.parse_tables(text) == [
        "tabHas",
        "tabHas Role",
        "tabWorkspace",
        "tabWorkspace Chart",
    ]


def test_the_probe_samples_until_stopped(monkeypatch):
    answers = iter([True, False, True] + [True] * 1000)
    monkeypatch.setattr(reconcile_result, "_probe_once", lambda url: next(answers))

    probe = reconcile_result.Probe("https://erp.example.com/api/method/ping", 100).start()
    time.sleep(0.35)
    summary = probe.stop()

    assert summary["requests"] >= 3
    assert summary["failed"] == 1


def test_a_refused_connection_is_a_failed_probe_not_an_error():
    assert reconcile_result._probe_once("http://127.0.0.1:9/") is False


def test_a_probe_request_that_raises_counts_as_a_failure_and_the_probe_goes_on(monkeypatch):
    """A cut-off response must not end the probe, or the reconcile result would understate the outage."""
    calls = iter([RuntimeError("cut off"), True, True])

    def flaky(url):
        outcome = next(calls, True)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(reconcile_result, "_probe_once", flaky)
    probe = reconcile_result.Probe("https://erp.example.com", 100).start()
    deadline = time.monotonic() + 5
    while len(probe.samples) < 3 and time.monotonic() < deadline:
        time.sleep(0.01)
    summary = probe.stop()

    assert summary["requests"] >= 3
    assert summary["failed"] >= 1


def test_a_probe_stopped_at_once_still_takes_one_sample(monkeypatch):
    """A pass that fails fast must not report zero requests because the thread never ran."""
    monkeypatch.setattr(reconcile_result, "_probe_once", lambda url: True)
    probe = reconcile_result.Probe("https://erp.example.com", 100).start()

    assert probe.stop()["requests"] >= 1


def test_an_incomplete_http_response_is_a_failed_request(monkeypatch):
    import http.client

    def cut_off(*args, **kwargs):
        raise http.client.IncompleteRead(b"")

    monkeypatch.setattr(reconcile_result.urllib.request, "urlopen", cut_off)

    assert reconcile_result._probe_once("https://erp.example.com") is False


def test_the_line_says_when_the_fixture_sync_was_skipped_and_only_then():
    result = ReconcileResult(environment="staging")
    assert "fixtures_skipped" not in result.as_dict()

    result.fixtures_skipped = True

    assert result.as_dict()["fixtures_skipped"] is True
