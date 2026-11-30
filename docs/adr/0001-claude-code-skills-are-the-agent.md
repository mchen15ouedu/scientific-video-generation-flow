# Claude Code skills are the agent, not a hosted service

The pipeline's agent is Claude Code itself. Each stage (research, script, render, Shorts, publish) is a Claude Code skill, and the skills call ordinary Python or Node scripts for the fixed steps: audio cleanup, rendering and uploads. We chose this over a standalone app built on the Claude API and hosted on a server. The creator approves at two Gates and records every Narration by hand, so the pipeline moves at a human pace anyway. Skills are the fastest to build and change, and they run on the existing Claude subscription.

## Consequences

Stages run only when the creator's machine is on. Moving a stage to an unattended hosted service later is a deliberate step, not the default.
