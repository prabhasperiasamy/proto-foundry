# Tests for the phase 4 Terraform (spec FR-49, NFR-05; plan sections 7.1 and 10.1; tasks T049):
# the sdd-coordinate job, which drafts gate decisions, and the dispatcher's right to start it.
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
  target = google_service_account.dispatch
  values = {
    email  = "sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-dispatch@sdd-test-project.iam.gserviceaccount.com"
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

run "the_coordinate_job_drafts_as_the_agent_with_the_light_size" {
  assert {
    condition     = google_cloud_run_v2_job.coordinate[0].name == "sdd-coordinate"
    error_message = "The coordinator's job is sdd-coordinate (plan section 10.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.coordinate[0].template[0].template[0].service_account
    == google_service_account.agent.email)
    error_message = "sdd-coordinate runs as sdd-agent, which may not start, change or cancel jobs (plan section 7.1)."
  }
  assert {
    condition = (google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].resources[0].limits.cpu == "2"
    && google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].resources[0].limits.memory == "4Gi")
    error_message = "sdd-coordinate has the light size (plan section 10.1)."
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].env :
      variable.value if variable.name == "SDD_JOB_KIND"
    ], "coordinate")
    error_message = "The coordinate job sets SDD_JOB_KIND=coordinate."
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].env :
      variable.name if length(variable.value_source) > 0
    ], "ANTHROPIC_API_KEY")
    error_message = "The coordinator runs Claude Code, so it reads the one credential secret, as the step jobs do."
  }
  assert {
    condition = (google_cloud_run_v2_job.coordinate[0].template[0].template[0].timeout == "3600s"
      && google_cloud_run_v2_job.coordinate[0].template[0].template[0].max_retries == 1
      && google_cloud_run_v2_job.coordinate[0].template[0].task_count == 1
      && google_cloud_run_v2_job.coordinate[0].location == "australia-southeast1"
    && google_cloud_run_v2_job.coordinate[0].deletion_protection == true)
    error_message = "One task, one retry, a 1-hour timeout, in Australia and protected."
  }
  assert {
    condition = (google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].image
    == google_cloud_run_v2_job.step["heavy"].template[0].template[0].containers[0].image)
    error_message = "The coordinate job runs the same image digest as the step jobs."
  }
}

run "only_the_dispatcher_may_start_the_coordinate_job" {
  assert {
    condition = (google_cloud_run_v2_job_iam_member.dispatch_launches_coordinate[0].name == "sdd-coordinate"
      && google_cloud_run_v2_job_iam_member.dispatch_launches_coordinate[0].role == "projects/sdd-test-project/roles/sddJobLauncher"
    && google_cloud_run_v2_job_iam_member.dispatch_launches_coordinate[0].member == "serviceAccount:sdd-dispatch@sdd-test-project.iam.gserviceaccount.com")
    error_message = "sdd-dispatch holds the launcher role on sdd-coordinate (plan section 7.1)."
  }
}

run "the_coordinate_job_is_told_the_vertex_settings_in_vertex_mode" {
  variables {
    auth_mode = "vertex"
  }
  assert {
    condition = contains([
      for variable in google_cloud_run_v2_job.coordinate[0].template[0].template[0].containers[0].env :
      variable.name
    ], "CLAUDE_CODE_USE_VERTEX")
    error_message = "In vertex mode the coordinator gets the Vertex variables, as the step jobs do."
  }
}

run "with_create_jobs_off_there_is_no_coordinate_job" {
  variables {
    create_jobs = false
  }
  assert {
    condition = (length(google_cloud_run_v2_job.coordinate) == 0
    && length(google_cloud_run_v2_job_iam_member.dispatch_launches_coordinate) == 0)
    error_message = "create_jobs = false makes no coordinate job and no binding on it."
  }
}
