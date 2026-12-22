# Tests for the phase 2 Terraform (spec FR-07, NFR-05, NFR-09, NFR-10; tasks T035): the light step
# job, and the regional log bucket with its sink and the exclusion on _Default.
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

# The light step job --------------------------------------------------------------------------

run "the_light_job_has_the_sizes_the_owner_accepted" {
  # Spec Q11, ADR-SDDC-06: light jobs 2 vCPU, 4 GiB and 6 hours.
  assert {
    condition     = google_cloud_run_v2_job.step["light"].name == "sdd-step-light"
    error_message = "The light step job is sdd-step-light (spec FR-07)."
  }
  assert {
    condition = (google_cloud_run_v2_job.step["light"].template[0].template[0].containers[0].resources[0].limits.cpu == "2"
    && google_cloud_run_v2_job.step["light"].template[0].template[0].containers[0].resources[0].limits.memory == "4Gi")
    error_message = "The light job has 2 vCPU and 4 GiB (spec Q11, NFR-10)."
  }
  assert {
    condition     = google_cloud_run_v2_job.step["light"].template[0].template[0].timeout == "21600s"
    error_message = "The light job's timeout is 6 hours (spec Q11)."
  }
}

run "the_light_job_is_told_its_own_timeout" {
  variables {
    light_timeout = "7200s"
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.step["light"].template[0].template[0].containers[0].env :
      variable.value if variable.name == "SDD_TASK_TIMEOUT"
    ], "7200s")
    error_message = "The light job passes its own timeout as SDD_TASK_TIMEOUT, for the stage retry (spec FR-31)."
  }
}

run "the_light_job_runs_like_the_heavy_one" {
  assert {
    condition = (google_cloud_run_v2_job.step["light"].template[0].template[0].max_retries == 1
      && google_cloud_run_v2_job.step["light"].template[0].task_count == 1
      && google_cloud_run_v2_job.step["light"].location == var.region
    && google_cloud_run_v2_job.step["light"].deletion_protection == true)
    error_message = "The light job runs one task, retries once, stays in the region and is protected, as the heavy one."
  }
  assert {
    condition = (google_cloud_run_v2_job.step["light"].template[0].template[0].containers[0].image
    == google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].image)
    error_message = "Both step jobs run the same image digest (ADR-SDDC-06)."
  }
  assert {
    condition = (sort([for variable in google_cloud_run_v2_job.step["light"].template[0].template[0].containers[0].env : variable.name])
    == sort([for variable in google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].env : variable.name]))
    error_message = "Both step jobs get the same variables: the bucket, the project, their timeout and the credential."
  }
}

run "the_heavy_job_keeps_its_name_and_sizes" {
  assert {
    condition = (google_cloud_run_v2_job.step["heavy"].name == "sdd-step"
      && google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].resources[0].limits.cpu == "8"
    && google_cloud_run_v2_job.step["heavy"].template[0].template[0].timeout == "86400s")
    error_message = "The heavy job stays sdd-step with 8 vCPU and 24 hours (spec Q11)."
  }
}

run "a_light_timeout_not_in_seconds_is_refused" {
  command = plan
  variables {
    light_timeout = "6h"
  }
  expect_failures = [var.light_timeout]
}

# Regional logs -------------------------------------------------------------------------------

run "the_log_bucket_is_in_the_region_with_the_owners_retention" {
  assert {
    condition     = google_logging_project_bucket_config.sdd.location == var.region
    error_message = "The log bucket is in the job region, in Australia (spec NFR-05)."
  }
  assert {
    condition     = google_logging_project_bucket_config.sdd.retention_days == 30
    error_message = "The log bucket keeps logs for log_retention_days."
  }
}

run "the_sink_routes_the_jobs_and_builds_logs_to_that_bucket" {
  assert {
    condition     = google_logging_project_sink.sdd.destination == "logging.googleapis.com/projects/sdd-test-project/locations/australia-southeast1/buckets/sdd-cloud"
    error_message = "The sink writes to the regional log bucket."
  }
  assert {
    condition = (strcontains(google_logging_project_sink.sdd.filter, "resource.type=\"cloud_run_job\"")
    && strcontains(google_logging_project_sink.sdd.filter, "resource.type=\"build\""))
    error_message = "The sink takes the Cloud Run jobs' logs and Cloud Build's logs (verification-notes.md items 3 and 4)."
  }
}

run "the_same_logs_are_kept_out_of_the_default_bucket" {
  assert {
    condition     = google_logging_project_exclusion.sdd.filter == google_logging_project_sink.sdd.filter
    error_message = "The exclusion on _Default matches exactly the logs the sink sends to Australia."
  }
}

run "a_log_retention_below_one_day_is_refused" {
  command = plan
  variables {
    log_retention_days = 0
  }
  expect_failures = [var.log_retention_days]
}
