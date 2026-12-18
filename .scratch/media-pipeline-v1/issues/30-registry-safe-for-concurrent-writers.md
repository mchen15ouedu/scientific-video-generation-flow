# 30: Registry is safe when two stages write at once

**What to build:** Two pipeline commands that save the registry at about the same time both keep their changes, so the morning run, or two research agents, can work on different Productions in parallel.

**Blocked by:** None (can start immediately)

**Status:** done 2026-12-15

- [x] Every command that changes the registry holds an exclusive lock from its load to its save, or re-reads and merges before saving and refuses on a conflict. Built the second: `save` re-reads and merges under a short lock, so no caller changed.
- [x] A command that can't get the lock within a set time fails with a clear message and writes nothing
- [x] A crash while holding the lock doesn't block later runs: a stale lock is detected and cleared. The lock is an OS lock, which the OS clears when the process holding it ends, so a crash never leaves a stale one.
- [x] A test runs two writers on different Productions at once, and both changes survive

## Comments

- Found 2026-12-02 in the first real-Idea test, where P001 and P002 were researched in parallel. `Registry.load` reads the file and `Registry.save` writes it back atomically with no lock, so the last writer wins.
  - `research write` checks every paper DOI against OpenAlex between its load and its save. That makes the window several seconds.
  - Not hit: the run avoided it by writing the two Briefs one after the other.
- The morning run (ticket 08) will want this before it runs stages for several Productions at once.
- 2026-12-15, built.
  - **How it works:**
    - `Registry.load` keeps a copy of the registry as it read it. `Registry.save` takes the lock, reads the file again, and writes only what this command changed since its load (`registry._merge`).
    - The merge pieces are each field of each Production, each Idea record, and each other top-level entry (`registry._units`). A piece another command saved in between is kept.
    - If both commands changed the same piece to different values, `save` refuses and names it, for example "both changed P001 research. Run the command again: it starts from the registry as it is now. Nothing recorded." The file is unchanged.
    - Two pickups at once can't both create the next code: the second is refused on `P00N question`.
    - The lock is `registry._locked`: an OS lock (`msvcrt.locking`, or `fcntl.flock` off Windows) on one byte of `content/registry.json.lock`. It is held only while `save` reads, merges and writes, a few milliseconds. The lock file stays as an empty file, and `.gitignore` lists it.
    - A save waits up to `registry.LOCK_TIMEOUT_SECONDS` (10 s). Then it fails, naming the lock file, and writes nothing.
    - No caller changed. The interface is still `Registry.load(path)`, the `record_*` methods, and `save()`. A new field (specs 32 and 37) needs nothing in the merge.
  - **The message says "Nothing recorded."**, not "Nothing written.". The media stages (graphics, narration, render) put their new media folder in place before they save the registry. A refused save leaves that media unrecorded, as any failure after the swap does today.
  - **Not covered:** a command that checks a Production at its start and saves much later still acts on what it read then. For example, `research write` checks for Script Approval before its OpenAlex checks. An approval saved in between isn't seen, since it is another field. Closing that needs the lock from load to save, which this spec didn't choose.
  - **README:** "Production registry" says how concurrent saves merge, what a refusal says, and the lock file.
  - **Tests** (`tests/test_registry.py`, new):
    - two commands load, change different Productions and save one after the other: both changes survive
    - a field one command removes (`clear_script`) stays removed beside another command's change
    - two commands change the same field: the second save refuses, names it, and leaves the file unchanged
    - two pickups both make `P002`: the second is refused
    - two real processes save 10 Productions each at the same moment: all 20 changes survive. Before the lock, one process failed on the shared temp file.
    - a process stuck in its save holds the lock: a save with a 0.5 s timeout fails clearly and writes nothing
    - that process is killed while holding the lock: the next save goes through at once
    - the fast suite: 458 passed
- 2026-12-17, code review: a Gate command checked its conditions and then saved, and the merge kept any change another command made meanwhile to a field the Gate didn't touch. So a Script Approval could be recorded on a Timed Script `research park` had just cleared.
  - **Changed:** `Registry.save(checked=[...])` takes the Productions a Gate's checks read. Under the lock it refuses, recording nothing, if another command changed any of them since: "Another command changed P001 while this one checked it. Run the command again: it checks the registry as it is now. Nothing recorded." approve-script, reopen-script and adopt-wording pass theirs. approve-style-guide checks the guide's file, not the registry, so it is unchanged.
  - `Registry.get` now returns a copy of the Production, so a later change to the registry never shows in a Production already read. Before, a Gate's own changes showed through it.
  - **Tests:** `tests/test_registry.py` (refused when the checked Production changed, saved beside a change to another one) and `tests/test_script_approval.py` (an approval with research parked meanwhile is refused).
