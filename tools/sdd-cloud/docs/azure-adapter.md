# Azure adapter notes

**Ready for review.** These are notes, not code (tasks T054; spec FR-54, NFR-13). They say how sdd-cloud's three cloud interfaces would map to Azure, what stays the same, and what an Azure build would still have to solve.

The Azure facts come from Microsoft's documentation, read on 11 Dec 2026 (see "Sources used"). Anything marked **Unverified** needs checking before an Azure build starts.

## What stays the same

sdd-cloud talks to a cloud only through three interfaces in `sdd_cloud/backends/base.py`: `ObjectStore`, `JobRunner` and `EventBus`. Everything above them stays as it is:
- the lease and its compare-and-swap rules;
- the queue and the dispatcher's slots;
- the job's entrypoint steps;
- the outcome and its classification;
- the gate suite's sharding and report;
- the merge step and the train;
- `sdd-cloud.yaml`;
- the laptop commands.

The tests already run all of it against a folder (`backends/localfs.py`); Google Cloud is the one real backend (`backends/gcp.py`). An Azure backend would be a third file beside them.

## `ObjectStore` → Azure Blob Storage

One storage account in an Australian region, with one container for sdd-cloud's objects. Keys stay the same, such as `features/F-NNN/lease.json`.

| Method | What it promises | Azure counterpart |
|---|---|---|
| `create(key, data)` | Write only if no object is there; else `AlreadyExists`. | Put Blob with `If-None-Match: *`. A blob that exists fails the condition (HTTP 412, Precondition Failed) → `AlreadyExists`. |
| `read(key)` | The bytes and the generation of the same version; `NotFound` if none. | Get Blob. Its response carries the content and that version's ETag together. 404 → `NotFound`. |
| `replace(key, data, generation)` | Overwrite only if still at `generation`; else `GenerationMismatch`. | Put Blob with `If-Match: <ETag>`. 412 → `GenerationMismatch`. |
| `delete(key, generation)` | Delete only if still at `generation`; else `GenerationMismatch`. | Delete Blob with `If-Match: <ETag>`. 412, or 404 because it has gone → `GenerationMismatch`, as `gcp.py` does today. |
| `list(prefix)` | Keys under a prefix, sorted. | List Blobs with `prefix`, then sorted, as the other backends do. |
| `put_bytes`, `put_file` | Write whatever is there. | Put Blob with no condition; a block upload for large files. |
| `get_file(key, path)` | Download; `NotFound` if none. | Get Blob to a file. 404 → `NotFound`. |

**The generation is an ETag.**
- On Azure it is an opaque string, not a number. The interface's type hint says `int`.
- sdd-cloud only passes a generation back to the store; it never compares one or does arithmetic on it (Observed: `lease.py` passes `lease.generation` to `replace` and `delete`, and nothing else uses it).
- So the hint widens to `int | str`, and no logic changes.

**Blob leases are not needed.**
- sdd-cloud's lease is an object guarded by conditional writes, not a storage lock.
- An Azure blob lease would need renewing while a stage runs, which adds a loop and a way to fail. Conditional writes do the whole job.
- **Decision for the Azure build (PROPOSAL):** use `If-Match` and `If-None-Match`, never blob leases.

**Versions.** The Google bucket keeps old versions of each object (FR-07). The Azure counterparts are blob versioning and soft delete on the storage account.

## `JobRunner` → Container Apps jobs with a manual trigger

One Container Apps environment in an Australian region, with one job per kind (step, coordinate, gate suite, nightly, dispatch), as on Google.

| Method | What it promises | Azure counterpart |
|---|---|---|
| `run(job, overrides)` | Start the job with these environment values; return the execution's name. | Jobs - Start (`POST .../Microsoft.App/jobs/{job}/start`), with a template in the body. The response names the execution. |
| `executions(job)` | Each execution's `name` and `state` (`running`, `succeeded`, `failed`, `cancelled`). | Jobs Executions - List. Its statuses map to the same four words. |
| `cancel(execution)` | Stop a running execution. | Stop Execution (`az containerapp job stop` with the execution's name). |

**A gap in `run`: the start template replaces the job's whole template.**
- Microsoft's documentation: an override replaces the job's entire template configuration, so the new one must hold all of it.
- Cloud Run instead adds the given environment values to the job's own.
- So the adapter must first read the job's template (Jobs - Get), add the overrides to the container's `env`, and send the whole template back.

**Environment values the job reads from Cloud Run:**

| Cloud Run gives | Used for | On Azure |
|---|---|---|
| `CLOUD_RUN_EXECUTION` | The execution's name in the lease, logs and outcome. | `CONTAINER_APP_JOB_EXECUTION_NAME` (documented for jobs). |
| `CLOUD_RUN_JOB` | The job's name in the audit trail. | No variable found. The adapter sets it in the overrides. |
| `CLOUD_RUN_TASK_ATTEMPT` | Which attempt this is, so a retry's outputs go to their own folder (`job/entrypoint.py`, `gate_suite.py`). | **Gap:** no documented counterpart. The job could count earlier attempts from the store: each attempt already writes its own folder. |
| `CLOUD_RUN_TASK_INDEX`, `CLOUD_RUN_TASK_COUNT` | Which shard a gate-suite task runs (`gate_suite.py`). | **Gap:** a job's `parallelism` runs replicas, but no replica index is documented. Instead, start `shards + 1` executions, each with its own `SDD_TASK_INDEX` and `SDD_TASK_COUNT` in the overrides. `gate_suite.py` would read those names first. |

**Other settings:**
- **Retries:** Cloud Run's `max_retries = 1` (FR-11) → the job's `replicaRetryLimit: 1`.
- **Time limits:** a task's timeout → `replicaTimeout`, in seconds. Heavy stages may run 24 h (`timeouts` in `sdd-cloud.yaml`). **Unverified:** the documentation found gives no upper limit for `replicaTimeout`; check it before an Azure build.
- **Size:** the heavy and gate-suite jobs run at 8 vCPU and 16 GiB. **Unverified:** whether the consumption plan allows that per replica, or a dedicated workload profile is needed.

## `EventBus` → objects in the store (not Event Grid)

- sdd-cloud's events are objects under `events/` in the store (`sdd_cloud/events.py`). `status` and `watch` read them, and there are no push notifications (spec Q6).
- So on Azure they stay blobs in the same container, with no new service.
- Event Grid is the Azure counterpart only if push is ever wanted. A `BlobCreated` subscription on the `events/` prefix would then deliver each event as it is written. Not proposed while spec Q6 stands.

## Google-specific parts outside the three interfaces

| On Google | Used for | On Azure |
|---|---|---|
| Cloud Logging, read with `gcloud logging read` (`sdd_cloud/cloud_logs.py`) | `sdd-cloud logs --follow` while a stage runs | A Log Analytics workspace attached to the Container Apps environment, read with a Logs query (`az monitor log-analytics query`). |
| Cloud Scheduler (`terraform/scheduler.tf`) | Starting dispatch and nightly | A Container Apps job with a schedule trigger. Dispatch and nightly are already their own jobs, so each gets its cron. |
| Secret Manager | The Claude credential | Key Vault, referenced as a Container Apps secret through a managed identity. |
| Artifact Registry and Cloud Build (`sdd_cloud/image_build.py`) | The image | Azure Container Registry, built with ACR Tasks. |
| Service accounts and a custom launch role (`terraform/iam.tf`) | Least privilege (NFR-02) | Managed identities, each with "Storage Blob Data Contributor" on the one container, and a custom role holding only the job start action for the dispatcher. |
| The Terraform `google` provider, and the residency check over the plan (`terraform/tests/check_locations.py`) | Building it, and NFR-05 | `azurerm`, and the same check, taught the Azure resource types and their `location`. |
| `auth_mode: vertex` | Claude through Google | **Gap:** no counterpart in these notes. The API key mode works as it does now. Whether Claude is offered through Azure in an Australian region is **Unverified**. |

## Residency (NFR-05)

- **Region:** Australia East (Sydney) is the Australian region that Microsoft's Container Apps pages list.
  - **Unverified:** whether Container Apps is now offered in Australia Southeast. A 2023 Microsoft answer said there were no plans then.
  - **Unverified:** that Storage, Key Vault, Log Analytics and the container registry are all offered in the same region. Check each in the current region list before choosing.
- **Code to change:** `sdd_cloud/config.py` accepts only regions that start `australia-`, which is Google's naming. Azure names the region `australiaeast`, with no hyphen. An Azure build must widen that check; it is the one rule in `config.py` that names a cloud.

## What an Azure build would add or change

1. `sdd_cloud/backends/azure.py`: `ObjectStore` and `JobRunner` as above, with tests against Azurite (Microsoft's local storage emulator) where it can stand in. The contract suite of T011 runs against it unchanged.
2. Job environment: the entrypoint and `gate_suite.py` read `SDD_TASK_INDEX`, `SDD_TASK_COUNT`, the attempt and the execution name from names the adapter sets, falling back to the Cloud Run names.
3. `cloud_logs.py`, `image_build.py` and the region check, as in the tables above.
4. A Terraform root for Azure, beside the Google one.

Each new dependency or service needs an ADR and a G3 change request first (AGENTS.md).

## Sources used

| Source | Version | Used for |
|---|---|---|
| `sdd_cloud/backends/base.py`, `gcp.py`, `localfs.py`; `sdd_cloud/lease.py`, `events.py`, `gate_suite.py`, `cloud_logs.py`, `config.py`; `job/entrypoint.py`; `terraform/*.tf` | `chore/sdd-cloud` at `be555456bf` | sdd-cloud's side (Observed) |
| [Jobs in Azure Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/jobs) | read 11 Dec 2026 | triggers, a start that replaces the template, `parallelism`, `replicaTimeout`, `replicaRetryLimit` |
| [Jobs - Start](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs/start?view=rest-resource-manager-containerapps-2025-07-01), [Jobs Executions - List](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs-executions/list?view=rest-resource-manager-containerapps-2025-01-01), [az containerapp job](https://learn.microsoft.com/en-us/cli/azure/containerapp/job?view=azure-cli-latest) | read 11 Dec 2026 | `run`, `executions`, `cancel` |
| [Manage environment variables on Azure Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/environment-variables) | read 11 Dec 2026 | `CONTAINER_APP_JOB_EXECUTION_NAME` |
| [Specifying conditional headers for Blob service operations](https://learn.microsoft.com/en-us/rest/api/storageservices/Specifying-Conditional-Headers-for-Blob-Service-Operations), [Manage concurrency in Blob Storage](https://learn.microsoft.com/en-us/azure/storage/blobs/concurrency-manage) | read 11 Dec 2026 | `If-Match`, `If-None-Match: *`, 412 |
| [Microsoft Q&A: Container Apps in other Australian regions](https://learn.microsoft.com/en-us/answers/questions/1152775/when-will-azure-containers-apps-be-available-in-ot) | 2023 answer | Australia Southeast (Unverified now) |
