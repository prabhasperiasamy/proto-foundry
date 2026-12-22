# Governed SDD workflow
`specify workflow run ./governed-sdd.workflow.yml -i spec="..."`. The run pauses at each gate; resume with `specify workflow resume <run_id>`.
Do **not** pass gate verdicts as `--input` in automation — a gate answered by a script is not a human review. The gate here is a pause; the binding approval is the approval record plus the PR review, checked by CI.
Command names may appear as `speckit.<cmd>`; check `specify workflow info governed-sdd` validates against your installed version.
