<!-- id: D01 | version: 2.7.0 | owner: product-owner | stage: intake | status: draft -->
# Baseline manifest — copy to `governance/baseline/BASELINE-MANIFEST.md`

Approved inputs every agent must use. Only the product owner edits this file.

| Input | Path | Version | Owner | Approved date | SHA-256 |
|---|---|---|---|---|---|
| Business intent | governance/baseline/business-intent.md | | | | |
| Functional specification | governance/baseline/functional-spec.md | | | | |
| Non-functional specification | governance/baseline/nfr-spec.md | | | | |
| Integration simulation specification | governance/baseline/integration-simulation-spec.md | | | | |
| Synthetic data specification | governance/baseline/synthetic-data-spec.md | | | | |
| Company policies (optional) | governance/baseline/policies/ | | | | |

## Status of these inputs
Say here, in one or two sentences, what approving this manifest means. For example: "These documents are the working baseline for building and testing in simulated mode. Where a document calls itself a draft or awaiting client approval, that approval is needed before a client release (G7), not before building."

## ID ranges
Use the IDs the inputs already carry and never renumber them: for example `FS-CAP-01`, `NFR-INT-05`, `SIM-MCK-03`, `SYN-SEED-01`, `CON-02`, `IT-103`. List any extra prefix in `governance/trace-prefixes.txt`.

## Known gaps at G0
| # | Gap / conflict | IDs | Owner | Decision due |
|---|---|---|---|---|
