# The two Cloud Scheduler entries (plan sections 10.1 and 12; spec FR-37, FR-40; tasks T046).
# Each POSTs to the Cloud Run Admin API's :run for its job, as the sdd-scheduler identity (the
# Cloud Run "jobs on schedule" page). Cloud Scheduler is offered in australia-southeast1
# (verification-notes.md item 5). Nothing is pushed to a person: spec Q6.

# Pausing (0.3.1). `paused` on each schedule follows schedules_paused. Left unset (null, the default), Terraform
# neither reads nor writes it, so a pause made by hand (gcloud scheduler jobs pause, or the owner's script)
# survives the next apply. Set true, an apply pauses every schedule; set false, it resumes them.
locals {
  run_jobs_api = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs"
}

# Queued work starts while the laptop is off (spec FR-37).
resource "google_cloud_scheduler_job" "dispatch" {
  count       = length(google_cloud_run_v2_job.dispatch)
  name        = "sdd-dispatch"
  paused      = var.schedules_paused
  description = "Starts the sdd-cloud dispatcher, which starts queued runs within the slot limits."
  region      = var.region
  schedule    = var.dispatch_interval
  time_zone   = "Etc/UTC"

  http_target {
    http_method = "POST"
    uri         = "${local.run_jobs_api}/${google_cloud_run_v2_job.dispatch[0].name}:run"

    oauth_token {
      service_account_email = google_service_account.scheduler.email
      scope                 = "https://www.googleapis.com/auth/cloud-platform"
    }
  }

  depends_on = [google_cloud_run_v2_job_iam_member.scheduler_launches_dispatch]
}

# The full browser suite on the newest base (spec FR-40, Q12).
resource "google_cloud_scheduler_job" "nightly" {
  count       = length(google_cloud_run_v2_job.nightly)
  name        = "sdd-nightly"
  paused      = var.schedules_paused
  description = "Starts the sdd-cloud nightly suite on the newest base."
  region      = var.region
  schedule    = var.nightly_schedule
  time_zone   = var.nightly_timezone

  http_target {
    http_method = "POST"
    uri         = "${local.run_jobs_api}/${google_cloud_run_v2_job.nightly[0].name}:run"

    oauth_token {
      service_account_email = google_service_account.scheduler.email
      scope                 = "https://www.googleapis.com/auth/cloud-platform"
    }
  }

  depends_on = [google_cloud_run_v2_job_iam_member.scheduler_launches_nightly]
}

# Engine feature ENG-01: the coordinator pass, every pass_interval (ENG1-FR-01, ENG1-FR-10).
resource "google_cloud_scheduler_job" "pass" {
  count       = length(google_cloud_run_v2_job.pass)
  name        = "sdd-pass"
  paused      = var.schedules_paused
  description = "Starts the sdd-cloud coordinator pass: the report of what waits for a person, the gate-overdue incident, a pr gate's suite."
  region      = var.region
  schedule    = var.pass_interval
  time_zone   = "Etc/UTC"

  http_target {
    http_method = "POST"
    uri         = "${local.run_jobs_api}/${google_cloud_run_v2_job.pass[0].name}:run"
    oauth_token {
      service_account_email = google_service_account.scheduler.email
      scope                 = "https://www.googleapis.com/auth/cloud-platform"
    }
  }

  depends_on = [google_cloud_run_v2_job_iam_member.scheduler_launches_pass]
}
