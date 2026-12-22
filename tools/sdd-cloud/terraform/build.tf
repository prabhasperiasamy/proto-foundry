# An optional Cloud Build trigger for the job image (plan sections 10.1 and 11; tasks T055).
# Off by default (enable_build_trigger = false): the owner builds with `sdd-cloud image build`, which runs
# `gcloud builds submit` with the same tools/sdd-cloud/image/cloudbuild.yaml.
#
# Turned on, a person pushing a tag that matches build_trigger_tag starts a build; a pushed branch never
# does, so a person still decides when to build. The build only pushes an image: the jobs keep running
# the digest in image_digest until the owner changes it and applies.
#
# Before turning it on, the owner connects the GitHub repository to Cloud Build once, in the console, in
# the same region (a 2nd-gen connection: the GitHub app and its token are set up there, never here), and
# names that repository in build_trigger_repository.

resource "google_service_account" "builder" {
  count        = var.enable_build_trigger ? 1 : 0
  account_id   = "sdd-builder"
  display_name = "sdd-cloud image builder (T055)"
}

resource "google_cloudbuild_trigger" "image" {
  count           = var.enable_build_trigger ? 1 : 0
  name            = "sdd-cloud-image"
  location        = var.region # a regional trigger, so the build runs in Australia (NFR-05)
  description     = "Builds the sdd-cloud job image when a person pushes a tag matching build_trigger_tag (T055)."
  filename        = "tools/sdd-cloud/image/cloudbuild.yaml"
  service_account = google_service_account.builder[0].id

  repository_event_config {
    repository = var.build_trigger_repository
    push {
      tag = var.build_trigger_tag
    }
  }

  substitutions = {
    _REGION = var.region
  }

  lifecycle {
    # A 2nd-gen trigger must be in its connection's region; this says so before the apply does.
    precondition {
      condition     = strcontains(var.build_trigger_repository, "/locations/${var.region}/")
      error_message = "build_trigger_repository must be connected in the trigger's region, ${var.region}."
    }
  }

  depends_on = [google_project_service.api]
}

# The builder pushes images to the sdd repository only, and writes its build log.
resource "google_artifact_registry_repository_iam_member" "builder_writes_images" {
  count      = var.enable_build_trigger ? 1 : 0
  location   = google_artifact_registry_repository.sdd.location
  repository = google_artifact_registry_repository.sdd.name
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.builder[0].member
}

# Log writing has no narrower scope than the project.
resource "google_project_iam_member" "builder_writes_logs" {
  count   = var.enable_build_trigger ? 1 : 0
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = google_service_account.builder[0].member
}
