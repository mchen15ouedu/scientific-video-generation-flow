# 30: Registry is safe when two stages write at once

**What to build:** Two pipeline commands that save the registry at about the same time both keep their changes, so the morning run, or two research agents, can work on different Productions in parallel.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Every command that changes the registry holds an exclusive lock from its load to its save, or re-reads and merges before saving and refuses on a conflict
- [ ] A command that can't get the lock within a set time fails with a clear message and writes nothing
- [ ] A crash while holding the lock doesn't block later runs: a stale lock is detected and cleared
- [ ] A test runs two writers on different Productions at once, and both changes survive

## Comments

- Found 2026-12-02 in the first real-Idea test, where P001 and P002 were researched in parallel. `Registry.load` reads the file and `Registry.save` writes it back atomically with no lock, so the last writer wins.
  - `research write` checks every paper DOI against OpenAlex between its load and its save. That makes the window several seconds.
  - Not hit: the run avoided it by writing the two Briefs one after the other.
- The morning run (ticket 08) will want this before it runs stages for several Productions at once.
