# Inputs for the sdd-cloud infrastructure (plan section 10.2).
# The owner's values live in their own owner.tfvars, which git ignores (spec Q3). Every location is
# checked here, because the repository's residency check knows only Azure regions (spec R8, NFR-05).

variable "project_id" {
  description = "The owner's Google Cloud project ID."
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be a Google Cloud project ID (6 to 30 lowercase letters, digits or hyphens)."
  }
}

variable "region" {
  description = "Where every regional resource lives."
  type        = string
  default     = "australia-southeast1"
  validation {
    condition     = startswith(var.region, "australia-")
    error_message = "region must be an Australian region (australia-*), spec NFR-05."
  }
}

variable "secondary_region" {
  description = "The second replica of the credential secret."
  type        = string
  default     = "australia-southeast2"
  validation {
    condition     = startswith(var.secondary_region, "australia-")
    error_message = "secondary_region must be an Australian region (australia-*), spec NFR-05."
  }
}

variable "image_digest" {
  description = "The job image's digest, printed by the image build. Never a tag (plan section 10.3)."
  type        = string
  validation {
    condition     = can(regex("^sha256:[0-9a-f]{64}$", var.image_digest))
    error_message = "image_digest must be a digest (sha256: and 64 hex characters), not a tag."
  }
}

variable "auth_mode" {
  description = "How the job signs in to Claude: api_key, oauth_token or vertex (plan section 7.3)."
  type        = string
  default     = "api_key"
  validation {
    condition     = contains(["api_key", "oauth_token", "vertex"], var.auth_mode)
    error_message = "auth_mode must be api_key, oauth_token or vertex."
  }
}

variable "vertex_region" {
  description = "Vertex AI region, used only when auth_mode is vertex."
  type        = string
  default     = "australia-southeast1"
  validation {
    condition     = startswith(var.vertex_region, "australia-")
    error_message = "vertex_region must be an Australian region (australia-*), spec NFR-05."
  }
}

# Sizes the owner accepted for the heavy class (spec Q11, ADR-SDDC-06).
variable "heavy_cpu" {
  description = "vCPUs for the heavy step job."
  type        = string
  default     = "8"
}

variable "heavy_memory" {
  description = "Memory for the heavy step job."
  type        = string
  default     = "16Gi"
}

variable "heavy_timeout" {
  description = "Longest run of one heavy execution, in seconds with an s (24 hours)."
  type        = string
  default     = "86400s"
  validation {
    condition     = can(regex("^[0-9]+s$", var.heavy_timeout))
    error_message = "heavy_timeout must be a number of seconds followed by s, for example 86400s."
  }
}

# Sizes the owner accepted for the light class (spec Q11, ADR-SDDC-06).
variable "light_cpu" {
  description = "vCPUs for the light step job."
  type        = string
  default     = "2"
}

variable "light_memory" {
  description = "Memory for the light step job."
  type        = string
  default     = "4Gi"
}

variable "light_timeout" {
  description = "Longest run of one light execution, in seconds with an s (6 hours)."
  type        = string
  default     = "21600s"
  validation {
    condition     = can(regex("^[0-9]+s$", var.light_timeout))
    error_message = "light_timeout must be a number of seconds followed by s, for example 21600s."
  }
}

variable "bucket_name" {
  description = "Name of the state bucket (bundles, state, leases, queue, events). Globally unique."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$", var.bucket_name))
    error_message = "bucket_name must be 3 to 63 lowercase letters, digits, dots, hyphens or underscores."
  }
}

# Retention. The plan sets no numbers, so the owner chooses them (example file).
variable "noncurrent_days" {
  description = "Days an overwritten or deleted object version is kept in the state bucket."
  type        = number
  validation {
    condition     = var.noncurrent_days >= 1 && floor(var.noncurrent_days) == var.noncurrent_days
    error_message = "noncurrent_days must be a whole number of days, 1 or more. Set it in owner.tfvars."
  }
}

variable "run_retention_days" {
  description = "Days a run's inputs and outputs (features/<F-NNN>/runs/) are kept."
  type        = number
  validation {
    condition     = var.run_retention_days >= 1 && floor(var.run_retention_days) == var.run_retention_days
    error_message = "run_retention_days must be a whole number of days, 1 or more. Set it in owner.tfvars."
  }
}

variable "event_retention_days" {
  description = "Days the events/ folder is kept."
  type        = number
  validation {
    condition     = var.event_retention_days >= 1 && floor(var.event_retention_days) == var.event_retention_days
    error_message = "event_retention_days must be a whole number of days, 1 or more. Set it in owner.tfvars."
  }
}

variable "log_retention_days" {
  description = "Days the regional log bucket keeps the jobs' and Cloud Build's logs."
  type        = number
  validation {
    condition     = var.log_retention_days >= 1 && floor(var.log_retention_days) == var.log_retention_days
    error_message = "log_retention_days must be a whole number of days, 1 or more. Set it in owner.tfvars."
  }
}

variable "image_keep" {
  description = "How many of the newest images the repository keeps."
  type        = number
  validation {
    condition     = var.image_keep >= 1 && floor(var.image_keep) == var.image_keep
    error_message = "image_keep must be a whole number, 1 or more. Set it in owner.tfvars."
  }
}

variable "labels" {
  description = "Labels added to every resource that takes them."
  type        = map(string)
  default     = {}
}

variable "create_jobs" {
  description = "false only on the very first apply, before the job's secret has a value (plan risk K9). Once the job exists, false does not remove it: the job keeps deletion_protection and Terraform stops. To switch auth_mode, follow docs/runbook.md."
  type        = bool
  default     = true
}

# The dispatcher and the nightly suite (phase 3; plan section 10.2).

variable "dispatch_interval" {
  description = "How often Cloud Scheduler starts sdd-dispatch, as a cron schedule (UTC). PROPOSAL: every 10 minutes."
  type        = string
  default     = "*/10 * * * *"
  validation {
    condition     = can(regex("^\\S+ \\S+ \\S+ \\S+ \\S+$", var.dispatch_interval))
    error_message = "dispatch_interval must be a cron schedule of five fields, for example */10 * * * *."
  }
}

variable "nightly_schedule" {
  description = "When Cloud Scheduler starts sdd-nightly, as a cron schedule in nightly_timezone (spec Q12)."
  type        = string
  default     = "0 1 * * *"
  validation {
    condition     = can(regex("^\\S+ \\S+ \\S+ \\S+ \\S+$", var.nightly_schedule))
    error_message = "nightly_schedule must be a cron schedule of five fields, for example 0 1 * * *."
  }
}

# The coordinator pass (engine feature ENG-01; ENG1-FR-01, ENG1-FR-10).

variable "pass_interval" {
  description = "How often Cloud Scheduler starts sdd-pass, the coordinator pass, as a cron schedule (UTC). PROPOSAL: every 15 minutes (spec ENG-01 Q1). pass_interval_minutes must say the same."
  type        = string
  default     = "*/15 * * * *"
  validation {
    condition     = can(regex("^\\S+ \\S+ \\S+ \\S+ \\S+$", var.pass_interval))
    error_message = "pass_interval must be a cron schedule of five fields, for example */15 * * * *."
  }
}

variable "pass_interval_minutes" {
  description = "pass_interval in minutes, given to the pass so that status can say when the pass is not running (a report older than two intervals)."
  type        = number
  default     = 15
  validation {
    condition     = var.pass_interval_minutes >= 1 && floor(var.pass_interval_minutes) == var.pass_interval_minutes
    error_message = "pass_interval_minutes must be a whole number of minutes, 1 or more."
  }
}

variable "pass_timeout" {
  description = "Longest run of one coordinator pass, in seconds with an s. PROPOSAL: 10 minutes; a pass with nothing waiting ends in under a minute (ENG1-NFR-02)."
  type        = string
  default     = "600s"
  validation {
    condition     = can(regex("^[0-9]+s$", var.pass_timeout))
    error_message = "pass_timeout must be a number of seconds followed by s, for example 600s."
  }
}

variable "nightly_timezone" {
  description = "The time zone of nightly_schedule (spec Q12)."
  type        = string
  default     = "Australia/Sydney"
}

variable "nightly_timeout" {
  description = "Longest run of the nightly suite, in seconds with an s. PROPOSAL: 6 hours."
  type        = string
  default     = "21600s"
  validation {
    condition     = can(regex("^[0-9]+s$", var.nightly_timeout))
    error_message = "nightly_timeout must be a number of seconds followed by s, for example 21600s."
  }
}

# The gate suite (spec FR-59, NFR-16; DEC-SDDC-GATE-01; tasks T079).

variable "gate_suite_shards" {
  description = "Shards of the unit and integration suite in one gate suite. The job runs this many tasks plus one for gitleaks and the browser specs. Must equal gate_suite.shards in sdd-cloud.yaml. DEC-SDDC-GATE-01 (the owner, 11 Dec 2026): 8."
  type        = number
  default     = 8
  validation {
    condition     = var.gate_suite_shards >= 1 && var.gate_suite_shards <= 20 && floor(var.gate_suite_shards) == var.gate_suite_shards
    error_message = "gate_suite_shards must be a whole number from 1 to 20."
  }
}

variable "gate_suite_timeout" {
  description = "Longest run of one gate suite task, in seconds with an s. PROPOSAL: 30 minutes, past NFR-16's 25, so a task that hangs ends and the report says incomplete."
  type        = string
  default     = "1800s"
  validation {
    condition     = can(regex("^[0-9]+s$", var.gate_suite_timeout))
    error_message = "gate_suite_timeout must be a number of seconds followed by s, for example 1800s."
  }
}

# The coordinator (phase 4; plan section 13).

variable "coordinate_timeout" {
  description = "Longest run of one coordinator draft, in seconds with an s. PROPOSAL: 1 hour."
  type        = string
  default     = "3600s"
  validation {
    condition     = can(regex("^[0-9]+s$", var.coordinate_timeout))
    error_message = "coordinate_timeout must be a number of seconds followed by s, for example 3600s."
  }
}

variable "enable_build_trigger" {
  description = "Build the job image in Cloud Build when a person pushes a tag matching build_trigger_tag (T055). Off: the owner builds with `sdd-cloud image build`."
  type        = bool
  default     = false
}

variable "build_trigger_repository" {
  description = "The Cloud Build repository the trigger watches: projects/<project>/locations/<region>/connections/<connection>/repositories/<repository>. The owner connects it once in the console. Empty while the trigger is off."
  type        = string
  default     = ""
  validation {
    condition     = var.build_trigger_repository == "" || can(regex("^projects/[^/]+/locations/australia-[a-z0-9-]+/connections/[^/]+/repositories/[^/]+$", var.build_trigger_repository))
    error_message = "build_trigger_repository must be projects/<project>/locations/australia-.../connections/<connection>/repositories/<repository>: a repository connected in Australia (NFR-05)."
  }
  validation {
    condition     = !var.enable_build_trigger || var.build_trigger_repository != ""
    error_message = "enable_build_trigger needs build_trigger_repository: connect the repository to Cloud Build first (T055)."
  }
}

variable "build_trigger_tag" {
  description = "A regular expression for the tags whose push starts a build (T055)."
  type        = string
  default     = "^sdd-cloud-image-.+$"
}

variable "enable_egress_allow_list" {
  description = "Send every job's traffic through the sdd-egress network, which allows out only egress_allowed_domains and Google APIs (T056). Off: Cloud Run's own egress. Costs money while on (network.tf)."
  type        = bool
  default     = false
}

variable "egress_allowed_domains" {
  description = "The sites the jobs may reach on HTTPS when the egress allow list is on, as exact host names (no wildcards: Cloud NGFW FQDN objects do not take them)."
  type        = list(string)
  default     = ["api.anthropic.com", "registry.npmjs.org"]
  validation {
    condition     = length(var.egress_allowed_domains) > 0 && alltrue([for name in var.egress_allowed_domains : can(regex("^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$", name))])
    error_message = "egress_allowed_domains must be exact host names, such as api.anthropic.com: no wildcard, scheme, path or port."
  }
}

variable "egress_subnet_range" {
  description = "The private address range of the sdd-egress subnet. Each running task takes addresses from it, so keep it at /24 or larger."
  type        = string
  default     = "10.80.0.0/24"
}

variable "schedules_paused" {
  description = "0.3.1: null (the default) leaves each schedule as it is, so a pause made by hand survives an apply; true pauses sdd-dispatch, sdd-nightly and sdd-pass; false resumes them."
  type        = bool
  default     = null
  nullable    = true
}

variable "protect_jobs" {
  description = "Terraform's deletion protection on every job (tasks T070). Set false only to tear everything down, as docs/runbook.md says (T057)."
  type        = bool
  default     = true
}
