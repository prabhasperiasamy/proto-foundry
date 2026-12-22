# The credential secret for the chosen auth mode (plan section 7.3; ADR-SDDC-08).
# Only the secret is created. The owner adds its value with
#   gcloud secrets versions add <secret> --data-file=-
# so the value never reaches Terraform's state (spec FR-12). There is deliberately no version
# resource in this module. Vertex mode uses the service account and needs no secret.

locals {
  credential_for_mode = {
    api_key     = { secret_id = "sdd-claude-api-key", variable = "ANTHROPIC_API_KEY" }
    oauth_token = { secret_id = "sdd-claude-oauth-token", variable = "CLAUDE_CODE_OAUTH_TOKEN" }
  }
  credential = lookup(local.credential_for_mode, var.auth_mode, null)
}

resource "google_secret_manager_secret" "credential" {
  count     = local.credential == null ? 0 : 1
  secret_id = local.credential.secret_id
  labels    = var.labels

  # Replicas in two Australian regions, never automatic (global) replication (spec NFR-05).
  replication {
    user_managed {
      replicas {
        location = var.region
      }
      replicas {
        location = var.secondary_region
      }
    }
  }

  depends_on = [google_project_service.api]
}

# Phase 7 (spec FR-89; ADR-SDDC-19; tasks T165): the GitHub App's private key, with which the coordinator
# pushes sdd/ branches and opens each wave's pull request. Only the secret is created: the owner adds the
# key with gcloud (runbook 10.1), so it never reaches Terraform's state. With no key stored, each push is
# refused with its reason, and nothing else stops: the job reads the key only when it pushes.
resource "google_secret_manager_secret" "github_app_key" {
  secret_id = "sdd-github-app-key"
  labels    = var.labels

  # Replicas in two Australian regions, never automatic (global) replication (spec NFR-05).
  replication {
    user_managed {
      replicas {
        location = var.region
      }
      replicas {
        location = var.secondary_region
      }
    }
  }

  depends_on = [google_project_service.api]
}
