# Tests for the phase 6 Terraform (spec FR-70; plan section 19.4; tasks T131).
# - The laptop's driver state (state/<commit>.tar.gz and state/latest.json) is deleted after
#   run_retention_days, as a run's files are. A laptop that has not synced for that long gets a
#   refusal that names sdd-cloud sync-base (cloud_status.check_snapshot_goes_with_base).
# - The coordinator job (start, requeue and coordinate kinds) can read state/ and base/ and write
#   leases and queue entries: its identity uses every object in the state bucket, bound on the bucket
#   with no condition. No new permission was needed (plan 19.4). Phase 7 gave the coordinator its own
#   identity, with the same bucket binding (T165; phase7.tftest.hcl).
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

run "the_bucket_keeps_the_laptops_driver_state_as_long_as_a_run" {
  assert {
    # A rule's condition and action are sets, so they are read with for, not by index.
    condition = anytrue([
      for rule in google_storage_bucket.state.lifecycle_rule :
      contains([for action in rule.action : action.type], "Delete")
      && anytrue([for when in rule.condition : when.age == 30 && contains(when.matches_prefix, "state/")])
    ])
    error_message = "The driver state snapshots under state/ are deleted after run_retention_days (FR-70)."
  }
}

run "the_base_bundles_are_never_deleted_by_age" {
  assert {
    condition = alltrue([
      for rule in google_storage_bucket.state.lifecycle_rule :
      alltrue([for when in rule.condition : !contains(coalesce(when.matches_prefix, []), "base/")])
    ])
    error_message = "No lifecycle rule deletes base/: the newest base must stay for the nightly suite and the starter."
  }
}

run "the_coordinator_reads_state_and_base_and_writes_leases_and_the_queue" {
  assert {
    condition = (google_cloud_run_v2_job.coordinate[0].template[0].template[0].service_account
    == google_service_account.coordinator.email)
    error_message = "The coordinator job runs as the coordinator identity (phase 7, T165)."
  }
  assert {
    condition = (google_storage_bucket_iam_member.coordinator_uses_state_objects.member == google_service_account.coordinator.member
      && google_storage_bucket_iam_member.coordinator_uses_state_objects.role == "roles/storage.objectUser"
      && google_storage_bucket_iam_member.coordinator_uses_state_objects.bucket == "sdd-test-state"
    && length(google_storage_bucket_iam_member.coordinator_uses_state_objects.condition) == 0)
    error_message = "The coordinator identity uses every object in the state bucket, with no condition, so the coordinator can read state/ and base/ and write features/*/lease.json and queue/ (FR-71, FR-73)."
  }
}
