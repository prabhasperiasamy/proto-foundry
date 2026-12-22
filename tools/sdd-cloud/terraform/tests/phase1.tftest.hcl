# Tests for the phase 1 Terraform (spec FR-07, FR-09, FR-10, FR-11, FR-12, NFR-05; tasks T013).
# They run with a mock Google provider: no credentials, no project, nothing is created.
# Run from tools/sdd-cloud/terraform: terraform init -backend=false && terraform test

mock_provider "google" {
  # The mock would invent a random member, which the provider's IAM resources refuse.
  mock_resource "google_service_account" {
    defaults = {
      email  = "sdd-agent@sdd-test-project.iam.gserviceaccount.com"
      member = "serviceAccount:sdd-agent@sdd-test-project.iam.gserviceaccount.com"
    }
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

run "a_region_outside_australia_is_refused" {
  command = plan
  variables {
    region = "us-central1"
  }
  expect_failures = [var.region]
}

run "a_secondary_region_outside_australia_is_refused" {
  command = plan
  variables {
    secondary_region = "asia-southeast1"
  }
  expect_failures = [var.secondary_region]
}

run "an_image_tag_instead_of_a_digest_is_refused" {
  command = plan
  variables {
    image_digest = "latest"
  }
  expect_failures = [var.image_digest]
}

run "the_step_job_runs_one_task_once_from_the_image_digest" {
  assert {
    condition     = google_cloud_run_v2_job.step["heavy"].template[0].template[0].max_retries == 1
    error_message = "max_retries must be 1: a usage limit would fail the retry too (spec FR-29, R11)."
  }
  assert {
    condition     = google_cloud_run_v2_job.step["heavy"].template[0].task_count == 1
    error_message = "One execution runs one task (spec FR-27)."
  }
  assert {
    condition     = endswith(google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].image, "@${var.image_digest}")
    error_message = "The job must name its image by digest, never by a tag (plan section 10.3)."
  }
  assert {
    condition = anytrue([
      for variable in google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].env :
      variable.name == "SDD_CLOUD_BUCKET" && variable.value == "sdd-test-state"
    ])
    error_message = "The job must be told its state bucket (sdd_cloud.backends.open_store)."
  }
}

run "the_state_bucket_is_private_versioned_and_in_one_australian_region" {
  assert {
    condition     = lower(google_storage_bucket.state.location) == var.region
    error_message = "The state bucket must be in var.region, a single Australian region (NFR-05)."
  }
  assert {
    condition     = google_storage_bucket.state.public_access_prevention == "enforced"
    error_message = "Public access prevention must be enforced (NFR-04)."
  }
  assert {
    condition     = google_storage_bucket.state.uniform_bucket_level_access == true
    error_message = "The state bucket must use uniform access (NFR-04)."
  }
  assert {
    condition     = google_storage_bucket.state.versioning[0].enabled == true
    error_message = "The state bucket must keep versions (NFR-04)."
  }
}

run "every_resource_that_takes_a_location_is_in_australia" {
  assert {
    condition     = google_artifact_registry_repository.sdd.location == var.region
    error_message = "The image repository must be in var.region."
  }
  assert {
    condition     = google_cloud_run_v2_job.step["heavy"].location == var.region
    error_message = "The step job must be in var.region."
  }
  assert {
    condition = alltrue([
      for replica in google_secret_manager_secret.credential[0].replication[0].user_managed[0].replicas :
      startswith(replica.location, "australia-")
    ])
    error_message = "Every replica of the credential secret must be in Australia."
  }
}

run "the_vertex_mode_has_no_credential_secret" {
  variables {
    auth_mode = "vertex"
  }
  assert {
    condition     = length(google_secret_manager_secret.credential) == 0
    error_message = "Vertex AI uses the service account, so no secret is created (plan section 7.3)."
  }
}

run "jobs_can_be_left_out_until_the_secret_has_a_value" {
  variables {
    create_jobs = false
  }
  assert {
    condition     = length(google_cloud_run_v2_job.step) == 0
    error_message = "create_jobs = false must create no job (plan risk K9)."
  }
}

# The provider's default for a Cloud Run job is deletion_protection = true; the module states it so
# that a provider change cannot quietly turn it off. Because of it, create_jobs = false never removes
# an existing job: switching auth_mode follows the runbook instead (docs/runbook.md; tasks T069).
run "the_step_job_keeps_deletion_protection" {
  command = plan
  assert {
    condition     = google_cloud_run_v2_job.step["heavy"].deletion_protection == true
    error_message = "The step job must set deletion_protection = true explicitly."
  }
}

# The owner's mode since 8 Dec 2026 (ADR-SDDC-08, changed): the subscription token from claude setup-token.
run "the_oauth_token_mode_reads_the_subscription_token_secret" {
  command = plan
  variables {
    auth_mode = "oauth_token"
  }
  assert {
    condition     = google_secret_manager_secret.credential[0].secret_id == "sdd-claude-oauth-token"
    error_message = "oauth_token mode keeps the token in the sdd-claude-oauth-token secret."
  }
  assert {
    condition = anytrue([
      for variable in google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].env :
      variable.name == "CLAUDE_CODE_OAUTH_TOKEN" && variable.value_source[0].secret_key_ref[0].secret == "sdd-claude-oauth-token"
    ])
    error_message = "The job must read CLAUDE_CODE_OAUTH_TOKEN from the secret, never as a plain value."
  }
}

# Phase 2 (tasks T023, T024; spec FR-31): the job retries a failed step only if enough of its time
# remains, so it must know its own timeout. Cloud Run does not give a task its timeout.
run "the_step_job_is_told_its_own_timeout" {
  command = plan
  variables {
    heavy_timeout = "7200s"
  }
  assert {
    condition = anytrue([
      for variable in google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].env :
      variable.name == "SDD_TASK_TIMEOUT" && variable.value == "7200s"
    ])
    error_message = "The step job must set SDD_TASK_TIMEOUT to its own timeout (spec FR-31)."
  }
}
