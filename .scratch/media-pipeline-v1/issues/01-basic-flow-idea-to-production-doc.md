# 01: Basic flow: Idea → Production Doc, all local

**What to build:** The creator types Ideas into a local Idea Inbox file and runs one command. Each new Idea either becomes a Production with a one-sentence Question, or is Parked with a one-line reason. A status line appears under the Idea, and each Production gets a local Production Doc with placeholder Research Brief and Timed Script sections. The creator records Script Approval with `/approve-script P###`. This ticket also sets up the repo structure later tickets build on, and the media folder outside OneDrive.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Pickup on an Idea Inbox with a few sample Ideas yields Productions with sequential codes (P001, P002, …), each with a one-sentence Question, or a Parked state with a reason
- [x] A note that holds several questions produces several candidate Questions; related Ideas can be merged into one Production
- [x] Each picked-up Idea gets one status line under it, and the creator's own text is never changed
- [x] Re-running pickup never reprocesses Ideas already handled
- [x] Each Production has a Production Doc with placeholder Research Brief and Timed Script sections
- [x] `/approve-script P###` records Script Approval. Nothing else, such as text in a doc or an email, can mark a Production approved (ADR 0003)
- [x] Media storage lives outside OneDrive; code and docs live in the repo

## Comments

- Merged to integration/media-pipeline-v1 as b0187d4.
- Open: the Script Approval guard is only the skill being user-only (`disable-model-invocation`). The CLI command could still be run directly through Bash; to be revisited at code review.
