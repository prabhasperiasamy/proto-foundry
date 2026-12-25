"""`sdd-cloud status` shows the coordinator pass's report first (ENG-01; spec ENG1-FR-08; tasks ENG1-T012, T013).

`status` is a viewer of the report the pass wrote: pending rows first, overdue gates marked, and a warning when
the newest pass is older than two intervals. `watch` prints a gate-overdue event with the command that acts.
"""
import datetime as dt
import json

from fake_cloud_run import FakeJobRunner
from test_monitoring import NOW, SLOTS, busy_bucket

from sdd_cloud.coordinator_pass import run_pass
from sdd_cloud.events import publish
from sdd_cloud.layout import PASS_STARTED_KEY, PENDING_REPORT_KEY
from sdd_cloud.monitoring import event_line, next_command, status_data, status_text


def passed(tmp_path, now=NOW, interval=15):
    store = busy_bucket(tmp_path)
    run_pass(store, FakeJobRunner(), tmp_path / "work", now=now, interval_minutes=interval)
    return store


def test_eng1_fr08_status_data_carries_the_newest_report_and_its_age(tmp_path):
    store = passed(tmp_path)

    data = status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=4))

    assert [row["feature"] for row in data["pending"]["rows"]] == ["F-101", "F-102", "F-103"]
    assert data["pending"]["overdue"] == ["F-103"] and data["pass_age_seconds"] == 240


def test_eng1_fr08_without_a_report_status_is_as_before(tmp_path):
    data = status_data(busy_bucket(tmp_path), FakeJobRunner(), SLOTS, now=NOW)

    assert data["pending"] is None and data["pass_age_seconds"] is None
    assert status_text(data).splitlines()[0].startswith("FEATURE")


def test_eng1_fr08_status_text_puts_the_pending_rows_first_with_overdue_marked(tmp_path):
    store = passed(tmp_path)

    lines = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=4))).splitlines()

    assert lines[0].startswith("pending") and "3 waiting" in lines[0] and "1 overdue" in lines[0]
    assert lines[1].startswith("  F-103") and "OVERDUE" in lines[1] and "sdd-cloud pull F-103" in lines[1]
    assert lines[2].startswith("  F-101") and "OVERDUE" not in lines[2]
    assert any(line.startswith("FEATURE") for line in lines)   # the table follows


def test_eng1_fr08_a_report_older_than_two_intervals_says_the_pass_is_not_running(tmp_path):
    store = passed(tmp_path, interval=15)

    late = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=31)))
    in_time = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=29)))

    assert late.splitlines()[0].startswith("the coordinator pass is NOT running") and "sdd-pass" in late.splitlines()[0]
    assert "31 minutes ago" in late.splitlines()[0]
    assert "NOT running" not in in_time


def test_eng1_fr08_the_json_report_is_the_same_data(tmp_path):
    store = passed(tmp_path)
    saved = json.loads(store.read(PENDING_REPORT_KEY)[0])

    data = status_data(store, FakeJobRunner(), SLOTS, now=NOW)

    assert data["pending"] == saved


def test_eng1_fr08_watch_prints_a_gate_overdue_event_with_its_command(tmp_path):
    store = busy_bucket(tmp_path)
    key = publish(store, "gate-overdue", "F-103", "F-103-run", None,
                  {"gate": "plan", "waits_for": "owner", "minutes": 56, "command": "sdd-cloud pull F-103"}, now=NOW)
    event = {**json.loads(store.read(key)[0]), "key": key}

    assert next_command(event) == "sdd-cloud pull F-103"
    assert "gate-overdue" in event_line(event) and "plan" in event_line(event) and "56" in event_line(event)


# The fault of 25 Dec 2026 (0.3.1): every pass was killed before it wrote a report, and status said nothing ----------

def started_mark(at, execution="sdd-pass-jzx45"):
    return json.dumps({"at": at.isoformat(timespec="seconds"), "execution": execution, "interval_minutes": 15,
                       "until": (at + dt.timedelta(seconds=540)).isoformat(timespec="seconds")}).encode()


def test_fault_25dec_status_says_when_a_pass_started_and_wrote_no_report_by_the_time_its_lock_ran_out(tmp_path):
    store = busy_bucket(tmp_path)
    store.put_bytes(PASS_STARTED_KEY, started_mark(NOW))

    data = status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=40))
    first = status_text(data).splitlines()[0]

    assert data["pending"] is None and data["pass_started"]["execution"] == "sdd-pass-jzx45"
    assert first.startswith("the coordinator pass started at ") and "sdd-pass-jzx45" in first
    assert "wrote no report" in first and "stopped before its end" in first and "40 minutes ago" in first


def test_fault_25dec_a_pass_that_started_moments_ago_with_no_report_ever_is_said_to_be_running(tmp_path):
    store = busy_bucket(tmp_path)
    store.put_bytes(PASS_STARTED_KEY, started_mark(NOW))

    first = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=2))).splitlines()[0]

    assert first.startswith("a coordinator pass started at ") and "no report yet" in first


def test_fault_25dec_a_start_newer_than_the_report_but_within_its_lock_is_a_pass_at_work_and_not_shown(tmp_path):
    store = passed(tmp_path)
    store.put_bytes(PASS_STARTED_KEY, started_mark(NOW + dt.timedelta(minutes=15), "sdd-pass-next"))

    text = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=16)))

    assert "sdd-pass-next" not in text and text.splitlines()[0].startswith("pending (pass at ")


def test_fault_25dec_a_start_newer_than_the_report_and_past_its_lock_is_the_fault_even_with_an_older_report(tmp_path):
    store = passed(tmp_path)
    store.put_bytes(PASS_STARTED_KEY, started_mark(NOW + dt.timedelta(minutes=15), "sdd-pass-next"))

    first = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW + dt.timedelta(minutes=30))).splitlines()[0]

    assert first.startswith("the coordinator pass started at ") and "sdd-pass-next" in first and "wrote no report" in first
