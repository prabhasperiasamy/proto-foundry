# Tests for the phase 3 Terraform (spec FR-07, FR-37, FR-40, NFR-05, Q6; plan sections 7.1, 10.1;
# tasks T046): the sdd-dispatch and sdd-nightly jobs, their own identities, the job launcher role
# with the permissions T008 confirmed, and the two Cloud Scheduler entries.
# They run with a mock Google provider: no credentials, no project, nothing is created.
# Run from tools/sdd-cloud/terraform: terraform init -backend=false && terraform test

mock_provider "google" {
  mock_resource "google_service_account" {
    defaults = {
      email  = "sdd-agent@sdd-test-project.iam.gserviceaccount.com"
      member = "serviceAccount:sdd-agent@sdd-test-project.iam.gserviceaccount.com"
    }
  }
}

# Each identity gets its own synthetic address, so the tests can tell them apart.
override_resource {
  target = google_service_account.dispatch
  values = {
    email  = "sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_service_account.nightly
  values = {
    email  = "sdd-nightly@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-nightly@sdd-test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_service_account.scheduler
  values = {
    email  = "sdd-scheduler@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-scheduler@sdd-test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_project_iam_custom_role.job_launcher
  values = {
    id   = "projects/sdd-test-project/roles/sddJobLauncher"
    name = "projects/sdd-test-project/roles/sddJobLauncher"
  }
}

# Synthetic test values. The owner's real values live only in their own *.tfvars file (spec Q3).
variables {
  project_id           = "sdd-test-project"
  bucket_name          = "sdd-test-state"
  image_digest         = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
  noncurrent_days      = 7
  run_retention_days   = 30
  event_retention_days = 30
  image_keep           = 3
  log_retention_days   = 30
}

# The dispatch job -----------------------------------------------------------------------------

run "the_dispatch_job_runs_the_dispatcher_as_its_own_identity" {
  assert {
    condition     = google_cloud_run_v2_job.dispatch[0].name == "sdd-dispatch"
    error_message = "The dispatcher's job is sdd-dispatch (plan section 10.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.dispatch[0].template[0].template[0].service_account
    == "sdd-dispatch@sdd-test-project.iam.gserviceaccount.com")
    error_message = "sdd-dispatch runs as the sdd-dispatch identity, not as the agent (plan section 7.1)."
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.dispatch[0].template[0].template[0].containers[0].env :
      variable.value if variable.name == "SDD_JOB_KIND"
    ], "dispatch")
    error_message = "The dispatch job sets SDD_JOB_KIND=dispatch."
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.dispatch[0].template[0].template[0].containers[0].env :
      variable.value if variable.name == "SDD_CLOUD_REGION"
    ], "australia-southeast1")
    error_message = "The dispatcher is told its region, to reach Cloud Run there."
  }
  assert {
    condition = length([
      for variable in google_cloud_run_v2_job.dispatch[0].template[0].template[0].containers[0].env :
      variable.name if length(variable.value_source) > 0
    ]) == 0
    error_message = "The dispatch job reads no secret (plan section 7.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.dispatch[0].template[0].template[0].max_retries == 1
      && google_cloud_run_v2_job.dispatch[0].template[0].task_count == 1
      && google_cloud_run_v2_job.dispatch[0].location == "australia-southeast1"
    && google_cloud_run_v2_job.dispatch[0].deletion_protection == true)
    error_message = "The dispatch job runs one task, retries once, stays in Australia and is protected."
  }
  assert {
    condition = (google_cloud_run_v2_job.dispatch[0].template[0].template[0].containers[0].image
    == google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].image)
    error_message = "The dispatch job runs the same image digest as the step jobs."
  }
}

# The nightly job ------------------------------------------------------------------------------

run "the_nightly_job_runs_the_suite_with_heavy_sizes_and_no_secret" {
  assert {
    condition     = google_cloud_run_v2_job.nightly[0].name == "sdd-nightly"
    error_message = "The nightly suite's job is sdd-nightly (plan section 10.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.nightly[0].template[0].template[0].service_account
    == "sdd-nightly@sdd-test-project.iam.gserviceaccount.com")
    error_message = "sdd-nightly runs as the sdd-nightly identity (plan section 7.1)."
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.nightly[0].template[0].template[0].containers[0].env :
      variable.value if variable.name == "SDD_JOB_KIND"
    ], "nightly")
    error_message = "The nightly job sets SDD_JOB_KIND=nightly."
  }
  assert {
    condition = length([
      for variable in google_cloud_run_v2_job.nightly[0].template[0].template[0].containers[0].env :
      variable.name if length(variable.value_source) > 0
    ]) == 0
    error_message = "The nightly suite needs no Claude, so its job reads no secret (plan section 7.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.nightly[0].template[0].template[0].containers[0].resources[0].limits.cpu == "8"
    && google_cloud_run_v2_job.nightly[0].template[0].template[0].containers[0].resources[0].limits.memory == "16Gi")
    error_message = "The nightly job has the heavy size: the full browser suite runs in it (plan section 10.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.nightly[0].location == "australia-southeast1"
    && google_cloud_run_v2_job.nightly[0].deletion_protection == true)
    error_message = "The nightly job stays in Australia and is protected."
  }
}

# Who may start which job -------------------------------------------------------------------------

run "the_job_launcher_role_has_only_the_permissions_t008_confirmed" {
  assert {
    condition = (sort(google_project_iam_custom_role.job_launcher.permissions) == sort([
      "run.jobs.run", "run.jobs.runWithOverrides", "run.jobs.get",
      "run.executions.get", "run.executions.list", "run.executions.cancel",
    ]))
    error_message = "The launcher role is exactly verification-notes.md item 1's six permissions."
  }
}

run "the_dispatcher_may_launch_only_the_step_jobs" {
  assert {
    condition = (sort([for binding in google_cloud_run_v2_job_iam_member.dispatch_launches_step : binding.name])
    == sort(["sdd-step", "sdd-step-light"]))
    error_message = "sdd-dispatch holds the launcher role on the two step jobs (and, from phase 4, on sdd-coordinate only)."
  }
  assert {
    condition = alltrue([for binding in google_cloud_run_v2_job_iam_member.dispatch_launches_step :
      binding.role == "projects/sdd-test-project/roles/sddJobLauncher"
    && binding.member == "serviceAccount:sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"])
    error_message = "The step jobs' binding is the launcher role for the sdd-dispatch identity."
  }
}

run "the_scheduler_may_launch_only_the_dispatch_and_nightly_jobs" {
  assert {
    condition = (sort([google_cloud_run_v2_job_iam_member.scheduler_launches_dispatch[0].name,
    google_cloud_run_v2_job_iam_member.scheduler_launches_nightly[0].name]) == sort(["sdd-dispatch", "sdd-nightly"]))
    error_message = "sdd-scheduler holds the launcher role on sdd-dispatch and sdd-nightly only."
  }
  assert {
    condition = (google_cloud_run_v2_job_iam_member.scheduler_launches_dispatch[0].member
      == "serviceAccount:sdd-scheduler@sdd-test-project.iam.gserviceaccount.com"
      && google_cloud_run_v2_job_iam_member.scheduler_launches_nightly[0].member
    == "serviceAccount:sdd-scheduler@sdd-test-project.iam.gserviceaccount.com")
    error_message = "The scheduler's bindings name the sdd-scheduler identity."
  }
}

run "the_new_identities_reach_the_state_bucket_only" {
  assert {
    condition = (google_storage_bucket_iam_member.dispatch_uses_state_objects.role == "roles/storage.objectUser"
      && google_storage_bucket_iam_member.dispatch_uses_state_objects.bucket == "sdd-test-state"
      && google_storage_bucket_iam_member.nightly_uses_state_objects.role == "roles/storage.objectUser"
    && google_storage_bucket_iam_member.nightly_uses_state_objects.bucket == "sdd-test-state")
    error_message = "sdd-dispatch and sdd-nightly use objects in the state bucket, bound on the bucket (plan section 7.1)."
  }
}

# The schedules ---------------------------------------------------------------------------------

run "the_scheduler_starts_the_dispatcher_every_interval" {
  assert {
    condition     = google_cloud_scheduler_job.dispatch[0].schedule == "*/10 * * * *"
    error_message = "By default the dispatcher runs every 10 minutes (dispatch_interval)."
  }
  assert {
    condition     = google_cloud_scheduler_job.dispatch[0].region == "australia-southeast1"
    error_message = "The Scheduler entry is in australia-southeast1 (verification-notes.md item 5)."
  }
  assert {
    condition = (google_cloud_scheduler_job.dispatch[0].http_target[0].uri
      == "https://run.googleapis.com/v2/projects/sdd-test-project/locations/australia-southeast1/jobs/sdd-dispatch:run"
    && google_cloud_scheduler_job.dispatch[0].http_target[0].http_method == "POST")
    error_message = "The entry POSTs to the Cloud Run Admin API's :run for sdd-dispatch (plan section 10.1)."
  }
  assert {
    condition = (google_cloud_scheduler_job.dispatch[0].http_target[0].oauth_token[0].service_account_email
    == "sdd-scheduler@sdd-test-project.iam.gserviceaccount.com")
    error_message = "The entry calls Cloud Run as the sdd-scheduler identity."
  }
}

run "the_scheduler_starts_the_nightly_suite_at_the_owners_time" {
  assert {
    condition = (google_cloud_scheduler_job.nightly[0].schedule == "0 1 * * *"
    && google_cloud_scheduler_job.nightly[0].time_zone == "Australia/Sydney")
    error_message = "The nightly suite runs at 01:00 Sydney time by default (spec Q12)."
  }
  assert {
    condition = (google_cloud_scheduler_job.nightly[0].http_target[0].uri
    == "https://run.googleapis.com/v2/projects/sdd-test-project/locations/australia-southeast1/jobs/sdd-nightly:run")
    error_message = "The nightly entry POSTs to :run for sdd-nightly."
  }
}

run "a_dispatch_interval_that_is_not_a_schedule_is_refused" {
  command = plan
  variables {
    dispatch_interval = "every ten minutes"
  }
  expect_failures = [var.dispatch_interval]
}

run "with_create_jobs_off_no_new_job_or_schedule_is_made" {
  variables {
    create_jobs = false
  }
  assert {
    condition = (length(google_cloud_run_v2_job.dispatch) == 0 && length(google_cloud_run_v2_job.nightly) == 0
    && length(google_cloud_scheduler_job.dispatch) == 0 && length(google_cloud_scheduler_job.nightly) == 0)
    error_message = "create_jobs = false makes no job and no schedule, as for the step jobs."
  }
}
