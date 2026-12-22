# An optional egress allow list for every job (plan sections 7.2 and 14 item 10; tasks T056; spec NFR-02).
# Off by default (enable_egress_allow_list = false): the jobs use Cloud Run's own egress, open to the internet.
#
# Turned on, every job sends all its traffic into the sdd-egress network (Direct VPC egress). There,
# a network firewall policy allows out only:
# - the sites in egress_allowed_domains, on HTTPS (by default the Anthropic API and the npm registry);
# - Google APIs, at the private.googleapis.com addresses, which a private DNS zone points every
#   googleapis.com name at (Private Google Access);
# and denies everything else. A leaked credential or token can then reach only those places (threat K6).
#
# It costs money while on, unlike the rest of the module when idle: Cloud NAT, the private DNS zone, and
# the named-site rule, which uses a Cloud NGFW Standard feature (FQDN objects) billed per GiB it evaluates.
# The owner checks the current prices before turning it on.
#
# The network is the jobs' own. Nothing else runs in it, so the policy needs no tags to say what it covers.

locals {
  egress_on = var.enable_egress_allow_list ? 1 : 0
  # Google's documented addresses for private.googleapis.com.
  private_googleapis_addresses = ["199.36.153.8", "199.36.153.9", "199.36.153.10", "199.36.153.11"]
}

resource "google_compute_network" "egress" {
  count                   = local.egress_on
  name                    = "sdd-egress"
  auto_create_subnetworks = false # one subnet, in the Australian region only (NFR-05)
  depends_on              = [google_project_service.api]
}

resource "google_compute_subnetwork" "egress" {
  count                    = local.egress_on
  name                     = "sdd-egress"
  region                   = var.region
  network                  = google_compute_network.egress[0].id
  ip_cidr_range            = var.egress_subnet_range
  private_ip_google_access = true
}

# Cloud Run jobs on Direct VPC egress have no public address, so NAT takes the allowed traffic out.
resource "google_compute_router" "egress" {
  count   = local.egress_on
  name    = "sdd-egress"
  region  = var.region
  network = google_compute_network.egress[0].id
}

resource "google_compute_router_nat" "egress" {
  count                              = local.egress_on
  name                               = "sdd-egress"
  region                             = var.region
  router                             = google_compute_router.egress[0].name
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

resource "google_compute_network_firewall_policy" "egress" {
  count       = local.egress_on
  name        = "sdd-egress"
  description = "sdd-cloud jobs may reach only the named sites and Google APIs (T056)."
}

resource "google_compute_network_firewall_policy_association" "egress" {
  count             = local.egress_on
  name              = "sdd-egress"
  firewall_policy   = google_compute_network_firewall_policy.egress[0].name
  attachment_target = google_compute_network.egress[0].id
}

resource "google_compute_network_firewall_policy_rule" "allow_named_sites" {
  count           = local.egress_on
  firewall_policy = google_compute_network_firewall_policy.egress[0].name
  rule_name       = "allow-named-sites"
  description     = "The sites in egress_allowed_domains, on HTTPS."
  priority        = 1000
  direction       = "EGRESS"
  action          = "allow"
  match {
    dest_fqdns = var.egress_allowed_domains
    layer4_configs {
      ip_protocol = "tcp"
      ports       = ["443"]
    }
  }
}

resource "google_compute_network_firewall_policy_rule" "allow_google_apis" {
  count           = local.egress_on
  firewall_policy = google_compute_network_firewall_policy.egress[0].name
  rule_name       = "allow-google-apis"
  description     = "Google APIs, at the private.googleapis.com addresses (Private Google Access)."
  priority        = 1100
  direction       = "EGRESS"
  action          = "allow"
  match {
    dest_ip_ranges = ["199.36.153.8/30"]
    layer4_configs {
      ip_protocol = "tcp"
      ports       = ["443"]
    }
  }
}

resource "google_compute_network_firewall_policy_rule" "deny_the_rest" {
  count           = local.egress_on
  firewall_policy = google_compute_network_firewall_policy.egress[0].name
  rule_name       = "deny-the-rest"
  description     = "Everything not allowed above."
  priority        = 65000
  direction       = "EGRESS"
  action          = "deny"
  match {
    dest_ip_ranges = ["0.0.0.0/0"]
    layer4_configs {
      ip_protocol = "all"
    }
  }
}

# Every googleapis.com name resolves to private.googleapis.com inside the network, so the jobs' Google
# API calls reach the addresses the policy allows.
resource "google_dns_managed_zone" "googleapis" {
  count       = local.egress_on
  name        = "sdd-egress-googleapis"
  dns_name    = "googleapis.com."
  description = "Private Google Access for the sdd-egress network (T056)."
  visibility  = "private"
  private_visibility_config {
    networks {
      network_url = google_compute_network.egress[0].id
    }
  }
}

resource "google_dns_record_set" "private_googleapis" {
  count        = local.egress_on
  managed_zone = google_dns_managed_zone.googleapis[0].name
  name         = "private.googleapis.com."
  type         = "A"
  ttl          = 300
  rrdatas      = local.private_googleapis_addresses
}

resource "google_dns_record_set" "all_googleapis" {
  count        = local.egress_on
  managed_zone = google_dns_managed_zone.googleapis[0].name
  name         = "*.googleapis.com."
  type         = "CNAME"
  ttl          = 300
  rrdatas      = ["private.googleapis.com."]
}
