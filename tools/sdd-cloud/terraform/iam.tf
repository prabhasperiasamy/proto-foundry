# The identity the step job runs as, and what it may touch (plan section 7.1).
# Bindings sit on the bucket and the secret, not the project, so the agent reaches nothing else.
# It has no permission to run, change or cancel jobs.

resource "google_service_account" "agent" {
  account_id   = "sdd-agent"
  display_name = "sdd-cloud step jobs"
  description  = "Runs sdd-step. Reads and writes the state bucket and reads the credential secret only."

  depends_on = [google_project_service.api]
}

resource "google_storage_bucket_iam_member" "agent_uses_state_objects" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.agent.member
}

resource "google_secret_manager_secret_iam_member" "agent_reads_credential" {
  count     = length(google_secret_manager_secret.credential)
  secret_id = google_secret_manager_secret.credential[0].id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.agent.member
}

# Vertex AI grants work only at project level: there is no per-model resource to bind to.
resource "google_project_iam_member" "agent_uses_vertex" {
  count   = var.auth_mode == "vertex" ? 1 : 0
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = google_service_account.agent.member
}

# The phase 3 identities and who may start which job -------------------------------------------
# Plan section 7.1; tasks T046. Bindings sit on the bucket and on each job, not the project. The
# agent identity above still cannot run, change or cancel any job.

resource "google_service_account" "dispatch" {
  account_id   = "sdd-dispatch"
  display_name = "sdd-cloud dispatcher"
  description  = "Runs sdd-dispatch. Starts the step jobs and reads their executions; uses the state bucket. No secrets."

  depends_on = [google_project_service.api]
}

resource "google_service_account" "nightly" {
  account_id   = "sdd-nightly"
  display_name = "sdd-cloud nightly suite"
  description  = "Runs sdd-nightly. Uses the state bucket only. No secrets."

  depends_on = [google_project_service.api]
}

resource "google_service_account" "gate_suite" {
  account_id   = "sdd-gate-suite"
  display_name = "sdd-cloud gate suite"
  description  = "Runs sdd-gate-suite. Uses the state bucket only. No secrets."

  depends_on = [google_project_service.api]
}

resource "google_service_account" "scheduler" {
  account_id   = "sdd-scheduler"
  display_name = "sdd-cloud scheduler"
  description  = "Cloud Scheduler's identity. May start sdd-dispatch, sdd-nightly and sdd-pass only."

  depends_on = [google_project_service.api]
}

resource "google_storage_bucket_iam_member" "dispatch_uses_state_objects" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.dispatch.member
}

resource "google_storage_bucket_iam_member" "nightly_uses_state_objects" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.nightly.member
}

resource "google_storage_bucket_iam_member" "gate_suite_uses_state_objects" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.gate_suite.member
}

# The "job launcher" role: the permissions verification-notes.md item 1 confirmed (T008). No actAs
# on the jobs' runtime identities: no page says executing a job needs it (Inferred there, to be
# tested in sandbox mode by a person).
resource "google_project_iam_custom_role" "job_launcher" {
  role_id     = "sddJobLauncher"
  title       = "sdd-cloud job launcher"
  description = "Run a Cloud Run job, with overrides; read the job; read, list and cancel its executions."
  permissions = [
    "run.jobs.run",
    "run.jobs.runWithOverrides",
    "run.jobs.get",
    "run.executions.get",
    "run.executions.list",
    "run.executions.cancel",
  ]

  depends_on = [google_project_service.api]
}

# The dispatcher may start the step jobs and no other.
resource "google_cloud_run_v2_job_iam_member" "dispatch_launches_step" {
  for_each = google_cloud_run_v2_job.step
  name     = each.value.name
  location = each.value.location
  role     = google_project_iam_custom_role.job_launcher.id
  member   = google_service_account.dispatch.member
}

# Cloud Scheduler may start the dispatcher, the nightly suite and the coordinator pass, and no other job.
resource "google_cloud_run_v2_job_iam_member" "scheduler_launches_dispatch" {
  count    = length(google_cloud_run_v2_job.dispatch)
  name     = google_cloud_run_v2_job.dispatch[0].name
  location = google_cloud_run_v2_job.dispatch[0].location
  role     = google_project_iam_custom_role.job_launcher.id
  member   = google_service_account.scheduler.member
}

resource "google_cloud_run_v2_job_iam_member" "scheduler_launches_nightly" {
  count    = length(google_cloud_run_v2_job.nightly)
  name     = google_cloud_run_v2_job.nightly[0].name
  location = google_cloud_run_v2_job.nightly[0].location
  role     = google_project_iam_custom_role.job_launcher.id
  member   = google_service_account.scheduler.member
}

# Engine feature ENG-01: Cloud Scheduler may start the coordinator pass too (ENG1-FR-10).
resource "google_cloud_run_v2_job_iam_member" "scheduler_launches_pass" {
  count    = length(google_cloud_run_v2_job.pass)
  name     = google_cloud_run_v2_job.pass[0].name
  location = google_cloud_run_v2_job.pass[0].location
  role     = google_project_iam_custom_role.job_launcher.id
  member   = google_service_account.scheduler.member
}

# The dispatcher may start the coordinator job too (plan section 7.1; tasks T049).
resource "google_cloud_run_v2_job_iam_member" "dispatch_launches_coordinate" {
  count    = length(google_cloud_run_v2_job.coordinate)
  name     = google_cloud_run_v2_job.coordinate[0].name
  location = google_cloud_run_v2_job.coordinate[0].location
  role     = google_project_iam_custom_role.job_launcher.id
  member   = google_service_account.dispatch.member
}

# Phase 7: the coordinator's own identity ------------------------------------------------------------
# Spec FR-89, SC-18; plan 20.4; ADR-SDDC-19; tasks T165. The coordinator job ran as sdd-agent, as the
# step jobs do. Now it alone reads the GitHub App's key, so it runs as its own identity: no step job,
# where Claude has Bash, can reach the key. It keeps what it had as sdd-agent: every object in the state
# bucket, the Claude credential (it drafts gate decisions) and, in vertex mode, Vertex AI. Like the
# agent, it cannot run, change or cancel any job.
resource "google_service_account" "coordinator" {
  account_id   = "sdd-coordinator"
  display_name = "sdd-cloud coordinator"
  description  = "Runs sdd-coordinate. Uses the state bucket, reads the credential secret and the GitHub App's key."

  depends_on = [google_project_service.api]
}

resource "google_storage_bucket_iam_member" "coordinator_uses_state_objects" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.coordinator.member
}

resource "google_secret_manager_secret_iam_member" "coordinator_reads_credential" {
  count     = length(google_secret_manager_secret.credential)
  secret_id = google_secret_manager_secret.credential[0].id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.coordinator.member
}

resource "google_project_iam_member" "coordinator_uses_vertex" {
  count   = var.auth_mode == "vertex" ? 1 : 0
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = google_service_account.coordinator.member
}

resource "google_secret_manager_secret_iam_member" "coordinator_reads_github_app_key" {
  secret_id = google_secret_manager_secret.github_app_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.coordinator.member
}

# Under wave approvals the coordinator queues each pr gate's suite, and the dispatcher starts it
# (tasks T157): the coordinator's identity still starts no job.
resource "google_cloud_run_v2_job_iam_member" "dispatch_launches_gate_suite" {
  count    = length(google_cloud_run_v2_job.gate_suite)
  name     = google_cloud_run_v2_job.gate_suite[0].name
  location = google_cloud_run_v2_job.gate_suite[0].location
  role     = google_project_iam_custom_role.job_launcher.id
  member   = google_service_account.dispatch.member
}
