# Tests for the phase 7 Terraform (spec FR-89, SC-18; plan sections 20.4, 20.5; ADR-SDDC-19; tasks T165).
# - One new secret, for the GitHub App's private key, kept in two Australian regions. Only the secret
#   is created: the owner adds the key with gcloud (runbook 10.1), so it never reaches Terraform's state.
# - The coordinator job runs as its own identity, sdd-coordinator, which alone reads that secret. It keeps
#   what it had as the agent identity: every object in the state bucket and the Claude credential. The
#   step jobs, where Claude has Bash, still run as sdd-agent, which cannot read the key.
# - The coordinator job is given the secret's name, never its value: it reads the key when it pushes.
# - The dispatcher may start the gate suite, which the coordinator queues under wave approvals (T157).
# They run with a mock Google provider: no credentials, no project, nothing is created.
# Run from a copy of tools/sdd-cloud/terraform: terraform init -backend=false && terraform test

mock_provider "google" {
  mock_resource "google_service_account" {
    defaults = {
      email  = "sdd-agent@sdd-test-project.iam.gserviceaccount.com"
      member = "serviceAccount:sdd-agent@sdd-test-project.iam.gserviceaccount.com"
    }
  }
  mock_resource "google_secret_manager_secret" {
    defaults = {
      id = "projects/sdd-test-project/secrets/sdd-test-secret"
    }
  }
}

# Each identity gets its own synthetic address, so the tests can tell them apart.
override_resource {
  target = google_service_account.coordinator
  values = {
    email  = "sdd-coordinator@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-coordinator@sdd-test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_service_account.dispatch
  values = {
    email  = "sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_secret_manager_secret.github_app_key
  values = {
    id = "projects/sdd-test-project/secrets/sdd-github-app-key"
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

run "one_secret_holds_the_app_key_in_australia" {
  assert {
    condition     = google_secret_manager_secret.github_app_key.secret_id == "sdd-github-app-key"
    error_message = "The GitHub App's key has its own secret, sdd-github-app-key."
  }
  assert {
    condition = (toset([
      for replica in google_secret_manager_secret.github_app_key.replication[0].user_managed[0].replicas : replica.location
    ]) == toset(["australia-southeast1", "australia-southeast2"]))
    error_message = "The key is kept in the two Australian regions only, never replicated globally (NFR-05)."
  }
  assert {
    condition     = output.github_app_key_secret == "sdd-github-app-key"
    error_message = "The runbook reads the secret's name from the output github_app_key_secret (runbook 10.1)."
  }
}

run "only_the_coordinator_identity_reads_the_app_key" {
  assert {
    condition = (google_secret_manager_secret_iam_member.coordinator_reads_github_app_key.member
      == "serviceAccount:sdd-coordinator@sdd-test-project.iam.gserviceaccount.com"
      && google_secret_manager_secret_iam_member.coordinator_reads_github_app_key.role == "roles/secretmanager.secretAccessor"
    && google_secret_manager_secret_iam_member.coordinator_reads_github_app_key.secret_id == "projects/sdd-test-project/secrets/sdd-github-app-key")
    error_message = "The coordinator identity, and only it, reads the GitHub App's key."
  }
  assert {
    condition     = google_secret_manager_secret_iam_member.agent_reads_credential[0].secret_id != "projects/sdd-test-project/secrets/sdd-github-app-key"
    error_message = "The agent identity's one secret binding is the Claude credential, never the app's key."
  }
}

run "the_coordinator_job_runs_as_its_own_identity_and_keeps_what_it_had" {
  assert {
    condition = (google_cloud_run_v2_job.coordinate[0].template[0].template[0].service_account
    == "sdd-coordinator@sdd-test-project.iam.gserviceaccount.com")
    error_message = "The coordinator job runs as sdd-coordinator, so no step job's identity can read the app's key."
  }
  assert {
    condition = alltrue([
      for class, job in google_cloud_run_v2_job.step :
      job.template[0].template[0].service_account == "sdd-agent@sdd-test-project.iam.gserviceaccount.com"
    ])
    error_message = "The step jobs still run as sdd-agent."
  }
  assert {
    condition = (google_storage_bucket_iam_member.coordinator_uses_state_objects.member
      == "serviceAccount:sdd-coordinator@sdd-test-project.iam.gserviceaccount.com"
      && google_storage_bucket_iam_member.coordinator_uses_state_objects.role == "roles/storage.objectUser"
    && length(google_storage_bucket_iam_member.coordinator_uses_state_objects.condition) == 0)
    error_message = "The coordinator still uses every object in the state bucket (FR-71, FR-73)."
  }
  assert {
    condition = (google_secret_manager_secret_iam_member.coordinator_reads_credential[0].member
    == "serviceAccount:sdd-coordinator@sdd-test-project.iam.gserviceaccount.com")
    error_message = "The coordinator still reads the Claude credential, to draft gate decisions (FR-49)."
  }
}

run "the_coordinator_job_is_given_the_key_s_name_never_its_value" {
  assert {
    condition = anytrue([
      for variable in google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].env :
      variable.name == "SDD_GITHUB_APP_KEY_SECRET" && variable.value == "sdd-github-app-key" && length(variable.value_source) == 0
    ])
    error_message = "The coordinator job gets the secret's name as a plain value and reads the key itself when it pushes."
  }
  assert {
    condition = alltrue(flatten([
      for class, job in google_cloud_run_v2_job.step : [
        for variable in job.template[0].template[0].containers[0].env : !startswith(variable.name, "SDD_GITHUB")
      ]
    ]))
    error_message = "No step job is told anything about the app's key."
  }
}

run "the_coordinator_uses_vertex_in_vertex_mode" {
  variables {
    auth_mode = "vertex"
  }
  assert {
    condition = (length(google_project_iam_member.coordinator_uses_vertex) == 1
    && google_project_iam_member.coordinator_uses_vertex[0].role == "roles/aiplatform.user")
    error_message = "In vertex mode the coordinator signs in to Claude as itself, as the agent does."
  }
}

run "the_dispatcher_may_start_the_gate_suite" {
  assert {
    condition = (google_cloud_run_v2_job_iam_member.dispatch_launches_gate_suite[0].member
      == "serviceAccount:sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
    && google_cloud_run_v2_job_iam_member.dispatch_launches_gate_suite[0].role == "projects/sdd-test-project/roles/sddJobLauncher")
    error_message = "Under wave approvals the coordinator queues the gate suite and the dispatcher starts it (T157)."
  }
}
