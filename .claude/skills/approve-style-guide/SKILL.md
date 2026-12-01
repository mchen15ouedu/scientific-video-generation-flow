---
name: approve-style-guide
description: Record your approval of the Style Guide in content/style-guide.md, e.g. /approve-style-guide.
disable-model-invocation: true
allowed-tools: Bash(C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline approve-style-guide)
---

# Approve Style Guide

The creator typed `/approve-style-guide`. This command is the Style Guide's Gate (ADR 0003): it is the only way the Style Guide gets approved, and Timed Scripts are written only after it.

1. From the repo root, run:

   ```bash
   C:/media_pipeline_data/venv/Scripts/python.exe -m media_pipeline approve-style-guide
   ```

2. Report the command's output line to the creator as it is. On exit code 1, report the error; nothing was recorded.

The approval covers the guide's text as it is now. If the creator edits the guide later, Timed Scripts stop until they run `/approve-style-guide` again.
