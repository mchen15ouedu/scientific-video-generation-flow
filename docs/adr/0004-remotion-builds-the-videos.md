# Remotion builds the videos, though the rest of the repo is Python

Masters and Shorts are composed and rendered with Remotion (React on Node), which adds a Node toolchain to an otherwise Python repo. We chose it over Python-only editing (MoviePy plus matplotlib animations) for three reasons:

- It renders the 16:9 Master and the 9:16 Shorts from one timeline (see ADR 0002).
- It handles charts, maps, captions and transitions as code.
- It ships official agent skills.

Remotion is free for teams of three or fewer; the licence changes if the team grows.

## Consequences

Node.js must be installed; it was not on the machine as of 2026-11-30. The Python side hands Remotion a description of each Segment's Shots and timing.
