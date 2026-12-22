# Terraform and provider pins for sdd-cloud (plan section 10.3; spec SC-06).
# The lock file (.terraform.lock.hcl) records the exact provider build and its checksums.

terraform {
  required_version = ">= 1.14.0, < 2.0.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "8.12.0"
    }
  }

  # State lives in a Cloud Storage bucket in Australia that the owner creates once by hand, because
  # the module's own bucket cannot hold its own state (ADR-SDDC-11). The owner names it at init:
  #   terraform init -backend-config="bucket=<state bucket name>"
  backend "gcs" {
    prefix = "sdd-cloud"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
