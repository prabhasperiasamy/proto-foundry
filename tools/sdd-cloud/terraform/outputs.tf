# What sdd-cloud and the owner need after an apply. No output holds a secret value.

output "state_bucket" {
  description = "The state bucket's name."
  value       = google_storage_bucket.state.name
}

output "image_repository" {
  description = "Where the image build pushes the sdd-cloud image."
  value       = "${google_artifact_registry_repository.sdd.location}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.sdd.repository_id}"
}

output "step_jobs" {
  description = "The step jobs' names by class (heavy, light); empty while create_jobs is false."
  value       = { for class, job in google_cloud_run_v2_job.step : class => job.name }
}

output "log_bucket" {
  description = "The regional log bucket that keeps the jobs' and Cloud Build's logs."
  value       = google_logging_project_bucket_config.sdd.id
}

output "agent_service_account" {
  description = "The identity the step jobs run as."
  value       = google_service_account.agent.email
}

output "credential_secret" {
  description = "The secret to add the credential to, or null in vertex mode."
  value       = one(google_secret_manager_secret.credential[*].secret_id)
}

output "coordinator_service_account" {
  description = "The identity the coordinator job runs as; it alone reads the GitHub App's key (phase 7)."
  value       = google_service_account.coordinator.email
}

output "github_app_key_secret" {
  description = "The secret to add the GitHub App's private key to (runbook 10.1)."
  value       = google_secret_manager_secret.github_app_key.secret_id
}
