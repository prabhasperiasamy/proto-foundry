# Regional logs (plan sections 8 and 10.1; spec FR-07, NFR-05; verification-notes.md items 3 and 4).
#
# Cloud Logging keeps a project's logs in its _Default bucket, in the global location, and an
# existing bucket cannot be moved. So a log bucket in var.region takes the Cloud Run jobs' logs and
# Cloud Build's logs (the image build), a sink routes them there, and an exclusion on the _Default
# sink stops a second copy going to the global bucket. The _Required bucket (admin activity and
# system event audit logs) cannot be changed from inside the project; that is an open question for
# the owner (phase 1 pack).
#
# The filter takes every Cloud Run job and every build in the project: the project is sdd-cloud's
# own, and keeping more in Australia is the safe side.

locals {
  sdd_logs = "resource.type=\"cloud_run_job\" OR resource.type=\"build\""
}

resource "google_logging_project_bucket_config" "sdd" {
  project        = var.project_id
  location       = var.region
  bucket_id      = "sdd-cloud"
  retention_days = var.log_retention_days

  depends_on = [google_project_service.api]
}

# A log bucket in the same project needs no grant for the sink: "When the destination is a log
# bucket in the same project as the sink, the sink is automatically authorized."
# (https://docs.cloud.google.com/logging/docs/export/configure_export_v2)
resource "google_logging_project_sink" "sdd" {
  name        = "sdd-cloud-to-australia"
  destination = "logging.googleapis.com/projects/${var.project_id}/locations/${var.region}/buckets/${google_logging_project_bucket_config.sdd.bucket_id}"
  filter      = local.sdd_logs
}

# A project-level exclusion applies to the _Default sink only ("Manages a logging exclusion in a
# project's _Default log sink", provider docs), so the sink above still receives these logs.
resource "google_logging_project_exclusion" "sdd" {
  name        = "sdd-cloud-logs-stay-in-australia"
  description = "These logs go to the sdd-cloud bucket in Australia instead (sink sdd-cloud-to-australia)."
  filter      = local.sdd_logs

  # Only once the sink exists, so there is no moment when the logs go nowhere.
  depends_on = [google_logging_project_sink.sdd]
}
