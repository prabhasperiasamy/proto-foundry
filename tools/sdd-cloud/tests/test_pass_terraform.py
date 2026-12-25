"""The Terraform for the coordinator pass, read as text (ENG-01; spec ENG1-FR-10, ENG1-NFR-01; tasks ENG1-T014,
ENG1-T015). `terraform validate` runs in a copy of the folder by hand; these checks hold the shape a validate
cannot: the job's kind, size, identity, no secret, the schedule and its validation, the residency check.
"""
import re

from driver import REPO_ROOT

TERRAFORM = REPO_ROOT / "tools" / "sdd-cloud" / "terraform"
JOBS = (TERRAFORM / "jobs.tf").read_text()
SCHEDULER = (TERRAFORM / "scheduler.tf").read_text()
IAM = (TERRAFORM / "iam.tf").read_text()
VARIABLES = (TERRAFORM / "variables.tf").read_text()


def block(text: str, header: str) -> str:
    """The text of one top-level resource or variable block."""
    start = text.index(header)
    depth, index = 0, start
    while True:
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
        index += 1


PASS_JOB = block(JOBS, 'resource "google_cloud_run_v2_job" "pass"')


def test_eng1_fr10_the_pass_job_exists_behind_create_jobs_at_its_own_small_size_as_the_dispatcher():
    assert 'name     = "sdd-pass"' in PASS_JOB
    assert "count    = var.create_jobs ? 1 : 0" in PASS_JOB
    assert "service_account = google_service_account.dispatch.email" in PASS_JOB
    assert "local.pass_size.cpu" in PASS_JOB and "local.pass_size.memory" in PASS_JOB
    assert "timeout         = var.pass_timeout" in PASS_JOB
    assert "image = local.image" in PASS_JOB   # the one image (spec section 7)


def test_eng1_fr10_the_pass_job_is_told_its_kind_and_interval_and_reads_no_secret():
    kind = re.search(r'name\s*=\s*"SDD_JOB_KIND"\s*value\s*=\s*"(\w+)"', PASS_JOB)
    assert kind and kind.group(1) == "pass"
    assert '"SDD_PASS_INTERVAL_MINUTES"' in PASS_JOB and "var.pass_interval_minutes" in PASS_JOB
    assert '"SDD_CLOUD_REGION"' in PASS_JOB   # to list executions, as the dispatcher does
    assert "secret" not in PASS_JOB.lower()   # ENG1-NFR-01: no secret env, no secret volume


def test_eng1_fr10_cloud_scheduler_starts_the_pass_on_the_interval_and_may_start_no_other_job():
    scheduler = block(SCHEDULER, 'resource "google_cloud_scheduler_job" "pass"')
    assert 'name        = "sdd-pass"' in scheduler
    assert "schedule    = var.pass_interval" in scheduler
    assert "google_cloud_run_v2_job.pass[0].name" in scheduler
    assert "google_service_account.scheduler.email" in scheduler
    assert 'resource "google_cloud_run_v2_job_iam_member" "scheduler_launches_pass"' in IAM
    launcher = block(IAM, 'resource "google_cloud_run_v2_job_iam_member" "scheduler_launches_pass"')
    assert "google_cloud_run_v2_job.pass[0].name" in launcher and "google_service_account.scheduler.member" in launcher


def test_eng1_fr10_the_interval_is_a_cron_schedule_and_the_minutes_say_the_same():
    interval = block(VARIABLES, 'variable "pass_interval"')
    assert 'default     = "*/15 * * * *"' in interval
    assert r'regex("^\\S+ \\S+ \\S+ \\S+ \\S+$", var.pass_interval)' in interval
    minutes = block(VARIABLES, 'variable "pass_interval_minutes"')
    assert "default     = 15" in minutes and "type        = number" in minutes
    timeout = block(VARIABLES, 'variable "pass_timeout"')
    assert 'default     = "600s"' in timeout


def test_eng1_fr10_the_residency_check_covers_the_new_resources():
    # Both resource types already carry a location in check_locations.py, so a pass job or schedule outside
    # Australia fails the owner's check after apply.
    check = (TERRAFORM / "tests" / "check_locations.py").read_text()
    assert '"google_cloud_run_v2_job"' in check and '"google_cloud_scheduler_job"' in check
    assert "location = var.region" in PASS_JOB
    assert "region      = var.region" in block(SCHEDULER, 'resource "google_cloud_scheduler_job" "pass"')


# The faults of December 2026 (0.3.1) -------------------------------------------------------------------------

NIGHTLY_JOB = block(JOBS, 'resource "google_cloud_run_v2_job" "nightly"')


def test_fault_25dec_the_pass_job_has_a_gibibyte_for_the_clone_of_the_base():
    """The dispatcher's 512Mi was not enough for git to unpack a 407 MB base (measured 25 Dec 2026)."""
    assert re.search(r'pass_size\s*=\s*\{[^}]*memory\s*=\s*"1Gi"', JOBS)
    assert 'dispatch_size = { cpu = "1", memory = "512Mi"' in JOBS   # the dispatcher itself clones nothing


def test_fault_dec_the_nightly_job_does_not_retry_and_tells_the_suite_its_timeout():
    """A suite stopped at its deadline is a result, so a retry only runs the same hours again (12 h a night, Dec 2026)."""
    assert "max_retries     = 0" in NIGHTLY_JOB
    assert re.search(r'name\s*=\s*"SDD_NIGHTLY_TIMEOUT_SECONDS"\s*\n\s*value\s*=\s*trimsuffix\(var.nightly_timeout, "s"\)',
                     NIGHTLY_JOB)


def test_fault_25dec_every_schedule_ignores_its_paused_state_so_a_pause_by_hand_survives_an_apply():
    """0.3.1 set `paused` from a variable that defaulted to null; the provider read that as false and an apply resumed
    all three schedules against the owner's instruction (25 Dec 2026). Terraform must not manage `paused` at all."""
    for name in ("dispatch", "nightly", "pass"):
        schedule = block(SCHEDULER, f'resource "google_cloud_scheduler_job" "{name}"')
        assert "paused" not in schedule.replace("ignore_changes = [paused]", ""), name
        assert re.search(r"lifecycle \{\s*ignore_changes = \[paused\]", schedule), name
    assert 'variable "schedules_paused"' not in VARIABLES
