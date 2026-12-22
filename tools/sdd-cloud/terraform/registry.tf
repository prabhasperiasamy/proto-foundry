# The Artifact Registry repository for the job image (plan sections 10.1 and 11).
# The cleanup policy keeps the newest image_keep images and deletes the rest. A job still pointing
# at an older digest loses its image, so the owner updates image_digest before building that many.

resource "google_artifact_registry_repository" "sdd" {
  repository_id = "sdd"
  location      = var.region
  format        = "DOCKER"
  description   = "sdd-cloud job image"
  labels        = var.labels

  cleanup_policy_dry_run = false

  # A keep policy wins over a delete policy, so together they keep only the newest images.
  cleanup_policies {
    id     = "keep-newest"
    action = "KEEP"
    most_recent_versions {
      keep_count = var.image_keep
    }
  }

  cleanup_policies {
    id     = "delete-the-rest"
    action = "DELETE"
    condition {
      tag_state = "ANY"
    }
  }

  depends_on = [google_project_service.api]
}
