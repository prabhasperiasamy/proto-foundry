# The Google Cloud APIs sdd-cloud uses (plan section 10.1). Vertex AI only in vertex mode; Compute and DNS only
# with the egress allow list (T056).
# disable_on_destroy is false: turning an API off could break something else in the project.

locals {
  apis = concat([
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "cloudscheduler.googleapis.com",
    "iam.googleapis.com",
    "logging.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "storage.googleapis.com",
    ], var.auth_mode == "vertex" ? ["aiplatform.googleapis.com"] : [],
  var.enable_egress_allow_list ? ["compute.googleapis.com", "dns.googleapis.com"] : []) # T056: the network and its private zone
}

resource "google_project_service" "api" {
  for_each           = toset(local.apis)
  service            = each.value
  disable_on_destroy = false
}
