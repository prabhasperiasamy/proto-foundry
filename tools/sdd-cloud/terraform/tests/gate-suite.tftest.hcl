# Tests for the gate suite's Terraform (spec FR-59, FR-60, NFR-05, NFR-16; DEC-SDDC-GATE-01; tasks
# T079): the sdd-gate-suite job, with one task per shard and one for gitleaks and the browser specs,
# all in parallel, its own identity, and how long the bucket keeps a suite.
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

override_resource {
  target = google_service_account.gate_suite
  values = {
    email  = "sdd-gate-suite@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-gate-suite@sdd-test-project.iam.gserviceaccount.com"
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

run "the_gate_suite_runs_8_shards_and_the_checks_task_at_once" {
  assert {
    condition     = google_cloud_run_v2_job.gate_suite[0].name == "sdd-gate-suite"
    error_message = "The gate suite's job is sdd-gate-suite, the name sdd-cloud gate-suite starts (FR-59)."
  }
  assert {
    condition = (google_cloud_run_v2_job.gate_suite[0].template[0].task_count == 9
    && google_cloud_run_v2_job.gate_suite[0].template[0].parallelism == 9)
    error_message = "DEC-SDDC-GATE-01: 8 shards and one checks task, all running at once (NFR-16)."
  }
  assert {
    condition = (google_cloud_run_v2_job.gate_suite[0].template[0].template[0].containers[0].resources[0].limits.cpu == "8"
    && google_cloud_run_v2_job.gate_suite[0].template[0].template[0].containers[0].resources[0].limits.memory == "16Gi")
    error_message = "DEC-SDDC-GATE-01: each task has the heavy size, 8 vCPU and 16 GiB."
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.gate_suite[0].template[0].template[0].containers[0].env :
      variable.value if variable.name == "SDD_JOB_KIND"
    ], "gate-suite")
    error_message = "The gate suite's job sets SDD_JOB_KIND=gate-suite."
  }
  assert {
    condition = (google_cloud_run_v2_job.gate_suite[0].template[0].template[0].timeout == "1800s"
    && google_cloud_run_v2_job.gate_suite[0].template[0].template[0].max_retries == 1)
    error_message = "A task that hangs ends after 30 minutes, past NFR-16's 25, and a task's own fault is retried once."
  }
  assert {
    condition = (google_cloud_run_v2_job.gate_suite[0].location == "australia-southeast1"
    && google_cloud_run_v2_job.gate_suite[0].deletion_protection == true)
    error_message = "The gate suite's job stays in Australia (NFR-05) and is protected."
  }
}

run "the_gate_suite_has_its_own_identity_and_no_secret" {
  assert {
    condition = (google_cloud_run_v2_job.gate_suite[0].template[0].template[0].service_account
    == "sdd-gate-suite@sdd-test-project.iam.gserviceaccount.com")
    error_message = "sdd-gate-suite runs as its own identity, never sdd-agent."
  }
  assert {
    condition = length([
      for variable in google_cloud_run_v2_job.gate_suite[0].template[0].template[0].containers[0].env :
      variable.name if length(variable.value_source) > 0
    ]) == 0
    error_message = "The suite needs no Claude, so its job reads no secret (FR-60)."
  }
  assert {
    condition = (google_storage_bucket_iam_member.gate_suite_uses_state_objects.member
      == "serviceAccount:sdd-gate-suite@sdd-test-project.iam.gserviceaccount.com"
      && google_storage_bucket_iam_member.gate_suite_uses_state_objects.role == "roles/storage.objectUser"
    && google_storage_bucket_iam_member.gate_suite_uses_state_objects.bucket == "sdd-test-state")
    error_message = "sdd-gate-suite uses objects in the state bucket only, bound on the bucket."
  }
}

run "the_bucket_keeps_a_gate_suite_as_long_as_a_run" {
  assert {
    # A rule's condition and action are sets, so they are read with for, not by index.
    condition = anytrue([
      for rule in google_storage_bucket.state.lifecycle_rule :
      contains([for action in rule.action : action.type], "Delete")
      && anytrue([for when in rule.condition : when.age == 30 && contains(when.matches_prefix, "gate-suite/")])
    ])
    error_message = "A gate suite's bundle, results and logs are deleted after run_retention_days, as a run's are."
  }
}

run "a_shard_count_the_suite_cannot_use_is_refused" {
  command = plan
  variables {
    gate_suite_shards = 0
  }
  expect_failures = [var.gate_suite_shards]
}
