# The two step jobs, sdd-step (heavy) and sdd-step-light (plan sections 6 and 10.1; ADR-SDDC-06).
# Both run the same image; the stage's class in sdd-cloud.yaml says which one runs it. Only their
# sizes and timeouts differ, because an execution cannot change its CPU or memory (spec R3).
# One execution runs one task (spec FR-27). Cloud Run retries a failed task at most once (FR-11).
# The entrypoint exits 0 for every classified result, a usage limit included, so that single retry
# is used only for infrastructure faults (FR-30, R11).

locals {
  image = "${google_artifact_registry_repository.sdd.location}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.sdd.repository_id}/sdd-cloud@${var.image_digest}"

  # Vertex mode's variables (plan section 7.3). The entrypoint removes every other credential first.
  vertex_variables = {
    CLAUDE_CODE_USE_VERTEX      = "1"
    CLOUD_ML_REGION             = var.vertex_region
    ANTHROPIC_VERTEX_PROJECT_ID = var.project_id
  }

  step_jobs = {
    heavy = { name = "sdd-step", cpu = var.heavy_cpu, memory = var.heavy_memory, timeout = var.heavy_timeout }
    light = { name = "sdd-step-light", cpu = var.light_cpu, memory = var.light_memory, timeout = var.light_timeout }
  }
}

# Phase 1 made the heavy job as step[0]. This keeps that same job under its class name: the plan
# shows it as moved, with no job created or deleted.
moved {
  from = google_cloud_run_v2_job.step[0]
  to   = google_cloud_run_v2_job.step["heavy"]
}

resource "google_cloud_run_v2_job" "step" {
  for_each = var.create_jobs ? local.step_jobs : {}
  name     = each.value.name
  location = var.region
  labels   = var.labels

  # Stated rather than left to the provider's default, so a provider change cannot turn it off.
  # Terraform therefore never deletes the job: create_jobs = false works only before the job exists,
  # and switching auth_mode follows docs/runbook.md instead (tasks T070).
  # protect_jobs = false is only for tearing everything down (docs/runbook.md, tasks T057).
  deletion_protection = var.protect_jobs

  template {
    task_count = 1

    template {
      # T056: with the egress allow list on, all of the job's traffic goes through the sdd-egress network.
      dynamic "vpc_access" {
        for_each = var.enable_egress_allow_list ? [1] : []
        content {
          egress = "ALL_TRAFFIC"
          network_interfaces {
            network    = google_compute_network.egress[0].id
            subnetwork = google_compute_subnetwork.egress[0].id
          }
        }
      }

      max_retries     = 1
      timeout         = each.value.timeout
      service_account = google_service_account.agent.email

      containers {
        image = local.image

        resources {
          limits = {
            cpu    = each.value.cpu
            memory = each.value.memory
          }
        }

        # Where the job finds its inputs and the lease (sdd_cloud.backends.open_store).
        env {
          name  = "SDD_CLOUD_BUCKET"
          value = google_storage_bucket.state.name
        }
        env {
          name  = "SDD_CLOUD_PROJECT"
          value = var.project_id
        }
        # Cloud Run does not tell a task its timeout; the job needs it to decide whether a failed
        # step can be retried in the time left (spec FR-31; tasks T024).
        env {
          name  = "SDD_TASK_TIMEOUT"
          value = each.value.timeout
        }

        # The credential, read from Secret Manager when the task starts. Never a plain value.
        dynamic "env" {
          for_each = local.credential == null ? [] : [local.credential]
          content {
            name = env.value.variable
            value_source {
              secret_key_ref {
                secret  = google_secret_manager_secret.credential[0].secret_id
                version = "latest"
              }
            }
          }
        }

        dynamic "env" {
          for_each = var.auth_mode == "vertex" ? local.vertex_variables : {}
          content {
            name  = env.key
            value = env.value
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.api,
    google_secret_manager_secret_iam_member.agent_reads_credential,
    google_storage_bucket_iam_member.agent_uses_state_objects,
  ]
}

# The dispatcher and nightly jobs ---------------------------------------------------------------
# Plan sections 10.1 and 12; spec FR-37, FR-40; tasks T046.
# Both run the step jobs' image, told what to be by SDD_JOB_KIND. Neither reads a secret: the
# dispatcher only starts jobs and the nightly suite needs no Claude (plan section 7.1).

locals {
  # PROPOSAL: the smallest size and a short timeout; one dispatcher pass takes seconds.
  dispatch_size = { cpu = "1", memory = "512Mi", timeout = "600s" }
  # 0.3.1: the coordinator pass clones the base to read its settings and run the driver's status. git's
  # index-pack on the first product's 407 MB base peaked near 950 MB with a thread per core and near 400 MB
  # with one (measured 25 Dec 2026); the job now uses one thread and has a gibibyte, so the base can grow.
  pass_size = { cpu = "1", memory = "1Gi" }
}

resource "google_cloud_run_v2_job" "dispatch" {
  count    = var.create_jobs ? 1 : 0
  name     = "sdd-dispatch"
  location = var.region
  labels   = var.labels

  deletion_protection = var.protect_jobs # as for the step jobs (tasks T070)

  template {
    task_count = 1

    template {
      # T056: with the egress allow list on, all of the job's traffic goes through the sdd-egress network.
      dynamic "vpc_access" {
        for_each = var.enable_egress_allow_list ? [1] : []
        content {
          egress = "ALL_TRAFFIC"
          network_interfaces {
            network    = google_compute_network.egress[0].id
            subnetwork = google_compute_subnetwork.egress[0].id
          }
        }
      }

      max_retries     = 1
      timeout         = local.dispatch_size.timeout
      service_account = google_service_account.dispatch.email

      containers {
        image = local.image

        resources {
          limits = {
            cpu    = local.dispatch_size.cpu
            memory = local.dispatch_size.memory
          }
        }

        env {
          name  = "SDD_JOB_KIND"
          value = "dispatch"
        }
        env {
          name  = "SDD_CLOUD_BUCKET"
          value = google_storage_bucket.state.name
        }
        env {
          name  = "SDD_CLOUD_PROJECT"
          value = var.project_id
        }
        # The dispatcher reaches Cloud Run in this region to list and start executions.
        env {
          name  = "SDD_CLOUD_REGION"
          value = var.region
        }
      }
    }
  }

  depends_on = [
    google_project_service.api,
    google_storage_bucket_iam_member.dispatch_uses_state_objects,
  ]
}

resource "google_cloud_run_v2_job" "nightly" {
  count    = var.create_jobs ? 1 : 0
  name     = "sdd-nightly"
  location = var.region
  labels   = var.labels

  deletion_protection = var.protect_jobs

  template {
    task_count = 1

    template {
      # T056: with the egress allow list on, all of the job's traffic goes through the sdd-egress network.
      dynamic "vpc_access" {
        for_each = var.enable_egress_allow_list ? [1] : []
        content {
          egress = "ALL_TRAFFIC"
          network_interfaces {
            network    = google_compute_network.egress[0].id
            subnetwork = google_compute_subnetwork.egress[0].id
          }
        }
      }

      # No retry (0.3.1). A failed suite is a result and exits 0; a suite that reaches its deadline is stored as
      # one too. The retry only ran the same six hours again: 12 hours at the heavy size every night of Dec 2026.
      max_retries     = 0
      timeout         = var.nightly_timeout
      service_account = google_service_account.nightly.email

      containers {
        image = local.image

        # The full browser suite runs here, so it has the heavy size (plan section 10.1).
        resources {
          limits = {
            cpu    = var.heavy_cpu
            memory = var.heavy_memory
          }
        }

        env {
          name  = "SDD_JOB_KIND"
          value = "nightly"
        }
        # 0.3.1: the job stops the suite ten minutes before this and stores the log and the stop as a result,
        # unless sdd-cloud.yaml names a shorter nightly.deadline_minutes.
        env {
          name  = "SDD_NIGHTLY_TIMEOUT_SECONDS"
          value = trimsuffix(var.nightly_timeout, "s")
        }
        env {
          name  = "SDD_CLOUD_BUCKET"
          value = google_storage_bucket.state.name
        }
        env {
          name  = "SDD_CLOUD_PROJECT"
          value = var.project_id
        }
      }
    }
  }

  depends_on = [
    google_project_service.api,
    google_storage_bucket_iam_member.nightly_uses_state_objects,
  ]
}

# The coordinator pass --------------------------------------------------------------------------
# Engine feature ENG-01 (ADR-ENGINE-02); spec ENG1-FR-01, ENG1-FR-10, ENG1-NFR-01. The gate watch in code:
# every pass_interval it reads the bucket, writes the report of what waits for a person, raises the
# gate-overdue incident and, outside wave approvals, queues a pr gate's suite. It runs the one image at
# the dispatcher's size and as the dispatcher's identity: it starts the suite job and uses the state
# objects, as the dispatcher does, and reads no secret. It decides nothing.

resource "google_cloud_run_v2_job" "pass" {
  count    = var.create_jobs ? 1 : 0
  name     = "sdd-pass"
  location = var.region
  labels   = var.labels

  deletion_protection = var.protect_jobs

  template {
    task_count = 1

    template {
      # T056: with the egress allow list on, all of the job's traffic goes through the sdd-egress network.
      dynamic "vpc_access" {
        for_each = var.enable_egress_allow_list ? [1] : []
        content {
          egress = "ALL_TRAFFIC"
          network_interfaces {
            network    = google_compute_network.egress[0].id
            subnetwork = google_compute_subnetwork.egress[0].id
          }
        }
      }

      # A pass exits 0 whatever it found (ENG1-FR-09); the retry is only for a fault of the job.
      max_retries     = 1
      timeout         = var.pass_timeout
      service_account = google_service_account.dispatch.email

      containers {
        image = local.image

        resources {
          limits = {
            cpu    = local.pass_size.cpu
            memory = local.pass_size.memory
          }
        }

        env {
          name  = "SDD_JOB_KIND"
          value = "pass"
        }
        # status compares the report's age with this: a report older than two intervals means the pass is not running.
        env {
          name  = "SDD_PASS_INTERVAL_MINUTES"
          value = tostring(var.pass_interval_minutes)
        }
        env {
          name  = "SDD_CLOUD_BUCKET"
          value = google_storage_bucket.state.name
        }
        env {
          name  = "SDD_CLOUD_PROJECT"
          value = var.project_id
        }
        # The pass lists the step, coordinator and suite jobs' executions in this region, as status does.
        env {
          name  = "SDD_CLOUD_REGION"
          value = var.region
        }
      }
    }
  }

  depends_on = [
    google_project_service.api,
    google_storage_bucket_iam_member.dispatch_uses_state_objects,
  ]
}

# The coordinator job ------------------------------------------------------------------------------
# Plan sections 10.1 and 13; spec FR-49; tasks T049. It drafts a gate's decision with Claude Code,
# with the one credential, like the step jobs, at the light size. Since phase 7 it runs as its own
# identity, sdd-coordinator, which alone reads the GitHub App's key (T165; iam.tf). The dispatcher
# starts it; its identity still cannot start any job.
resource "google_cloud_run_v2_job" "coordinate" {
  count    = var.create_jobs ? 1 : 0
  name     = "sdd-coordinate"
  location = var.region
  labels   = var.labels

  deletion_protection = var.protect_jobs

  template {
    task_count = 1

    template {
      # T056: with the egress allow list on, all of the job's traffic goes through the sdd-egress network.
      dynamic "vpc_access" {
        for_each = var.enable_egress_allow_list ? [1] : []
        content {
          egress = "ALL_TRAFFIC"
          network_interfaces {
            network    = google_compute_network.egress[0].id
            subnetwork = google_compute_subnetwork.egress[0].id
          }
        }
      }

      # A retry keeps any draft the first attempt wrote.
      max_retries     = 1
      timeout         = var.coordinate_timeout
      service_account = google_service_account.coordinator.email # phase 7: its own identity (T165)

      containers {
        image = local.image

        resources {
          limits = {
            cpu    = var.light_cpu
            memory = var.light_memory
          }
        }

        env {
          name  = "SDD_JOB_KIND"
          value = "coordinate"
        }
        env {
          name  = "SDD_CLOUD_BUCKET"
          value = google_storage_bucket.state.name
        }
        env {
          name  = "SDD_CLOUD_PROJECT"
          value = var.project_id
        }
        # Phase 7 (T165): the GitHub App's secret, by name only. The job reads the key when it pushes.
        env {
          name  = "SDD_GITHUB_APP_KEY_SECRET"
          value = google_secret_manager_secret.github_app_key.secret_id
        }

        # The credential, read from Secret Manager when the task starts. Never a plain value.
        dynamic "env" {
          for_each = local.credential == null ? [] : [local.credential]
          content {
            name = env.value.variable
            value_source {
              secret_key_ref {
                secret  = google_secret_manager_secret.credential[0].secret_id
                version = "latest"
              }
            }
          }
        }

        dynamic "env" {
          for_each = var.auth_mode == "vertex" ? local.vertex_variables : {}
          content {
            name  = env.key
            value = env.value
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.api,
    google_secret_manager_secret_iam_member.coordinator_reads_credential,
    google_storage_bucket_iam_member.coordinator_uses_state_objects,
  ]
}

# The gate suite --------------------------------------------------------------------------------------
# Spec FR-59, FR-60, NFR-16; DEC-SDDC-GATE-01; tasks T079. `sdd-cloud gate-suite` starts it from the
# laptop. Task i runs shard i+1 of the unit and integration suite; the last task runs gitleaks and the
# browser specs. All tasks run at once, each in its own container of the heavy size. It runs no
# Claude, so it reads no secret.
resource "google_cloud_run_v2_job" "gate_suite" {
  count    = var.create_jobs ? 1 : 0
  name     = "sdd-gate-suite"
  location = var.region
  labels   = var.labels

  deletion_protection = var.protect_jobs

  template {
    task_count  = var.gate_suite_shards + 1
    parallelism = var.gate_suite_shards + 1

    template {
      # T056: with the egress allow list on, all of the job's traffic goes through the sdd-egress network.
      dynamic "vpc_access" {
        for_each = var.enable_egress_allow_list ? [1] : []
        content {
          egress = "ALL_TRAFFIC"
          network_interfaces {
            network    = google_compute_network.egress[0].id
            subnetwork = google_compute_subnetwork.egress[0].id
          }
        }
      }

      # A failed test is a result and exits 0, so this retry is only for a fault of the task itself.
      max_retries     = 1
      timeout         = var.gate_suite_timeout
      service_account = google_service_account.gate_suite.email

      containers {
        image = local.image

        resources {
          limits = {
            cpu    = var.heavy_cpu
            memory = var.heavy_memory
          }
        }

        env {
          name  = "SDD_JOB_KIND"
          value = "gate-suite"
        }
        env {
          name  = "SDD_CLOUD_BUCKET"
          value = google_storage_bucket.state.name
        }
        env {
          name  = "SDD_CLOUD_PROJECT"
          value = var.project_id
        }
      }
    }
  }

  depends_on = [
    google_project_service.api,
    google_storage_bucket_iam_member.gate_suite_uses_state_objects,
  ]
}
