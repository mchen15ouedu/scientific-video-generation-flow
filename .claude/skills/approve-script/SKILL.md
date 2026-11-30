---
name: approve-script
description: Record your Script Approval for one Production, e.g. /approve-script P001.
disable-model-invocation: true
argument-hint: P###
allowed-tools: Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline approve-script *)
---

# Approve script

The creator typed `/approve-script $ARGUMENTS`. This command is the Script Approval Gate (ADR 0003): it is the only way a Production gets Script Approval.

1. Check that `$ARGUMENTS` is exactly one Production code: `P` followed by digits, such as `P001`. If it is anything else, tell the creator the expected form and stop.
2. From the repo root, run, with that code in place of `P###`:

   ```bash
   C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline approve-script P###
   ```

3. Report the command's output line to the creator as it is. On exit code 1, report the error; nothing was recorded.
