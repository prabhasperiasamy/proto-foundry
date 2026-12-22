# Tests for the phase 5 Terraform (plan sections 10.1 and 10.2; tasks T055, T056).
# T055: an optional Cloud Build trigger that builds the job image when a person pushes a matching tag.
# Off by default: the owner builds with `sdd-cloud image build`.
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
  target = google_service_account.builder
  values = {
    id     = "projects/sdd-test-project/serviceAccounts/sdd-builder@sdd-test-project.iam.gserviceaccount.com"
    email  = "sdd-builder@sdd-test-project.iam.gserviceaccount.com"
    member = "serviceAccount:sdd-builder@sdd-test-project.iam.gserviceaccount.com"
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

# --- T055: the build trigger -------------------------------------------------------------------

run "the_build_trigger_is_off_by_default" {
  command = plan
  assert {
    condition = (length(google_cloudbuild_trigger.image) == 0
      && length(google_service_account.builder) == 0
      && length(google_artifact_registry_repository_iam_member.builder_writes_images) == 0
    && length(google_project_iam_member.builder_writes_logs) == 0)
    error_message = "With enable_build_trigger off there is no trigger and no builder identity (plan section 10.1)."
  }
}

run "with_the_trigger_on_a_pushed_tag_builds_the_image_in_australia" {
  variables {
    enable_build_trigger     = true
    build_trigger_repository = "projects/sdd-test-project/locations/australia-southeast1/connections/sdd-github/repositories/sdd-sample"
  }
  assert {
    condition = (google_cloudbuild_trigger.image[0].name == "sdd-cloud-image"
      && google_cloudbuild_trigger.image[0].location == "australia-southeast1"
    && google_cloudbuild_trigger.image[0].filename == "tools/sdd-cloud/image/cloudbuild.yaml")
    error_message = "The trigger runs the image's own build file, in the Australian region (NFR-05)."
  }
  assert {
    condition = (google_cloudbuild_trigger.image[0].repository_event_config[0].repository == var.build_trigger_repository
      && google_cloudbuild_trigger.image[0].repository_event_config[0].push[0].tag == "^sdd-cloud-image-.+$"
    && google_cloudbuild_trigger.image[0].repository_event_config[0].push[0].branch == null)
    error_message = "Only a pushed tag starts a build, never a pushed branch: a person decides when to build."
  }
  assert {
    condition     = google_cloudbuild_trigger.image[0].substitutions["_REGION"] == "australia-southeast1"
    error_message = "The build's image goes to the Artifact Registry repository in the same region."
  }
  assert {
    condition = (google_cloudbuild_trigger.image[0].service_account
    == "projects/sdd-test-project/serviceAccounts/sdd-builder@sdd-test-project.iam.gserviceaccount.com")
    error_message = "The trigger builds as its own sdd-builder identity, not Cloud Build's default one."
  }
}

run "the_builder_may_write_images_only_to_the_sdd_repository" {
  variables {
    enable_build_trigger     = true
    build_trigger_repository = "projects/sdd-test-project/locations/australia-southeast1/connections/sdd-github/repositories/sdd-sample"
  }
  assert {
    condition = (google_artifact_registry_repository_iam_member.builder_writes_images[0].repository == google_artifact_registry_repository.sdd.name
      && google_artifact_registry_repository_iam_member.builder_writes_images[0].role == "roles/artifactregistry.writer"
    && google_artifact_registry_repository_iam_member.builder_writes_images[0].member == "serviceAccount:sdd-builder@sdd-test-project.iam.gserviceaccount.com")
    error_message = "sdd-builder may push images to the sdd repository only (plan section 7.1)."
  }
  assert {
    condition = (google_project_iam_member.builder_writes_logs[0].role == "roles/logging.logWriter"
    && google_project_iam_member.builder_writes_logs[0].member == "serviceAccount:sdd-builder@sdd-test-project.iam.gserviceaccount.com")
    error_message = "sdd-builder may write its build log, which cloudbuild.yaml sends to Cloud Logging only."
  }
}

run "the_trigger_needs_a_connected_repository" {
  command = plan
  variables {
    enable_build_trigger = true
  }
  expect_failures = [var.build_trigger_repository]
}

run "a_repository_outside_australia_is_refused" {
  command = plan
  variables {
    enable_build_trigger     = true
    build_trigger_repository = "projects/sdd-test-project/locations/us-central1/connections/sdd-github/repositories/sdd-sample"
  }
  expect_failures = [var.build_trigger_repository]
}

run "the_repository_must_be_in_the_trigger_region" {
  command = plan
  variables {
    enable_build_trigger     = true
    build_trigger_repository = "projects/sdd-test-project/locations/australia-southeast2/connections/sdd-github/repositories/sdd-sample"
  }
  expect_failures = [google_cloudbuild_trigger.image]
}

# --- T056: the egress allow list -------------------------------------------------------------

run "the_egress_allow_list_is_off_by_default" {
  command = plan
  assert {
    condition = (length(google_compute_network.egress) == 0
      && length(google_compute_network_firewall_policy.egress) == 0
      && length(google_compute_router_nat.egress) == 0
    && length(google_cloud_run_v2_job.step["heavy"].template[0].template[0].vpc_access) == 0)
    error_message = "With enable_egress_allow_list off there is no network, and the jobs keep Cloud Run's own egress."
  }
}

run "with_the_allow_list_on_every_job_sends_all_traffic_through_the_network" {
  variables {
    enable_egress_allow_list = true
  }
  assert {
    condition = alltrue([
      for job in [google_cloud_run_v2_job.step["heavy"], google_cloud_run_v2_job.step["light"], google_cloud_run_v2_job.dispatch[0],
      google_cloud_run_v2_job.nightly[0], google_cloud_run_v2_job.coordinate[0], google_cloud_run_v2_job.gate_suite[0]] :
      job.template[0].template[0].vpc_access[0].egress == "ALL_TRAFFIC"
      && job.template[0].template[0].vpc_access[0].network_interfaces[0].subnetwork == google_compute_subnetwork.egress[0].id
    ])
    error_message = "Every job sends all its traffic through the sdd-egress subnet (Direct VPC egress), so the allow list applies to it."
  }
  assert {
    condition = (google_compute_network.egress[0].auto_create_subnetworks == false
      && google_compute_subnetwork.egress[0].region == "australia-southeast1"
      && google_compute_subnetwork.egress[0].private_ip_google_access == true
    && google_compute_router_nat.egress[0].region == "australia-southeast1")
    error_message = "One subnet and its NAT, in the Australian region; Google APIs are reached privately (NFR-05)."
  }
}

run "only_the_named_sites_and_google_apis_are_allowed_out" {
  variables {
    enable_egress_allow_list = true
  }
  assert {
    condition = (google_compute_network_firewall_policy_rule.allow_named_sites[0].direction == "EGRESS"
      && google_compute_network_firewall_policy_rule.allow_named_sites[0].action == "allow"
      && toset(google_compute_network_firewall_policy_rule.allow_named_sites[0].match[0].dest_fqdns) == toset(["api.anthropic.com", "registry.npmjs.org"])
    && google_compute_network_firewall_policy_rule.allow_named_sites[0].match[0].layer4_configs[0].ports == tolist(["443"]))
    error_message = "By default only the Anthropic API and the npm registry are allowed, on HTTPS (plan section 7.2)."
  }
  assert {
    condition = (google_compute_network_firewall_policy_rule.allow_google_apis[0].action == "allow"
    && google_compute_network_firewall_policy_rule.allow_google_apis[0].match[0].dest_ip_ranges == tolist(["199.36.153.8/30"]))
    error_message = "Google APIs are allowed only at the private.googleapis.com addresses."
  }
  assert {
    condition = (google_compute_network_firewall_policy_rule.deny_the_rest[0].action == "deny"
      && google_compute_network_firewall_policy_rule.deny_the_rest[0].match[0].dest_ip_ranges == tolist(["0.0.0.0/0"])
      && google_compute_network_firewall_policy_rule.deny_the_rest[0].priority > google_compute_network_firewall_policy_rule.allow_named_sites[0].priority
    && google_compute_network_firewall_policy_rule.deny_the_rest[0].priority > google_compute_network_firewall_policy_rule.allow_google_apis[0].priority)
    error_message = "Everything else is denied, after the two allow rules."
  }
  assert {
    condition     = google_compute_network_firewall_policy_association.egress[0].attachment_target == google_compute_network.egress[0].id
    error_message = "The policy applies to the sdd-egress network."
  }
}

run "google_api_names_resolve_to_the_private_addresses" {
  variables {
    enable_egress_allow_list = true
  }
  assert {
    condition = (google_dns_managed_zone.googleapis[0].dns_name == "googleapis.com."
    && google_dns_managed_zone.googleapis[0].visibility == "private")
    error_message = "A private zone for googleapis.com, seen only from the sdd-egress network."
  }
  assert {
    condition = (google_dns_record_set.private_googleapis[0].name == "private.googleapis.com."
      && toset(google_dns_record_set.private_googleapis[0].rrdatas) == toset(["199.36.153.8", "199.36.153.9", "199.36.153.10", "199.36.153.11"])
      && google_dns_record_set.all_googleapis[0].name == "*.googleapis.com."
    && google_dns_record_set.all_googleapis[0].rrdatas == tolist(["private.googleapis.com."]))
    error_message = "Every googleapis.com name points at private.googleapis.com (Private Google Access)."
  }
}

run "the_owner_may_name_another_site" {
  variables {
    enable_egress_allow_list = true
    egress_allowed_domains   = ["api.anthropic.com", "registry.npmjs.org", "mirror.example.test"]
  }
  assert {
    condition     = contains(google_compute_network_firewall_policy_rule.allow_named_sites[0].match[0].dest_fqdns, "mirror.example.test")
    error_message = "A site the owner adds to egress_allowed_domains is allowed out."
  }
}

run "a_wildcard_site_is_refused" {
  command = plan
  variables {
    enable_egress_allow_list = true
    egress_allowed_domains   = ["*.example.test"]
  }
  expect_failures = [var.egress_allowed_domains]
}

# --- T057: tear down (docs/runbook.md) ---------------------------------------------------------

run "every_job_keeps_deletion_protection_by_default" {
  command = plan
  assert {
    condition = alltrue([
      for job in [google_cloud_run_v2_job.step["heavy"], google_cloud_run_v2_job.step["light"], google_cloud_run_v2_job.dispatch[0],
      google_cloud_run_v2_job.nightly[0], google_cloud_run_v2_job.coordinate[0], google_cloud_run_v2_job.gate_suite[0]] :
      job.deletion_protection == true
    ])
    error_message = "Every job keeps deletion protection unless the owner sets protect_jobs = false to tear down (tasks T070, T057)."
  }
}

run "protect_jobs_false_lets_a_tear_down_delete_every_job" {
  command = plan
  variables {
    protect_jobs = false
  }
  assert {
    condition = alltrue([
      for job in [google_cloud_run_v2_job.step["heavy"], google_cloud_run_v2_job.step["light"], google_cloud_run_v2_job.dispatch[0],
      google_cloud_run_v2_job.nightly[0], google_cloud_run_v2_job.coordinate[0], google_cloud_run_v2_job.gate_suite[0]] :
      job.deletion_protection == false
    ])
    error_message = "protect_jobs = false turns deletion protection off on all six jobs, so Terraform can delete them at tear down."
  }
}
