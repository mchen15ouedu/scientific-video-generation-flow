# The creator edits the script's words in the Production Doc, and the pipeline reads them back

The creator wants to change a line's words themselves, so the captions say exactly what they record. Before this, the only way into a Timed Script was the JSON Claude writes, and the creator had edited three copies by hand: the Production Doc, the Reading Sheet and a hand-made edit sheet. Each time Claude folded the edits back by hand. Asked which copy is the one to edit, the creator answered on 2026-12-16: "Production Doc". So the words are edited in the doc's `## Timed Script` section, and `script import P###` reads them back into the Timed Script and checks them again. Until now the pipeline wrote the doc but never read it back. It still never reads state or approvals from it (ADR 0003): only the creator's words, and only when `script import` runs.

## Consequences

- The creator edits the Segment titles, the numbered lines with their Source tags, the Hooks, the questions of Shorts 2 and 3, and the Follow-up candidates. The rest of the doc is regenerated, and the note under its title says so. The Reading Sheet is a generated, read-only print view of the approved Timed Script; no separate edit sheet is made.
- `script import` keeps what each kept line had (its Sources and Shot), remaps the Shots, flags new lines with no Source tag, refuses a reordered, deleted or added Segment, and runs every `script write` check again. A refusal writes nothing and leaves the edits in the doc for the creator to fix.
- Edits that break a rule are surfaced for the creator, never silently accepted or rewritten. Claude finds the Source of a new fact in the Research Brief, or asks.
- It works only before Script Approval. After it, the creator reopens the script first (ADR 0006). Their edits wait in the doc until then. Adopting spoken wording (ADR 0007) stays a separate Gate for an approved script.
- Regenerating the doc over edits not yet imported, and checking the Reading Sheet against the Timed Script before recording, are spec 47's.
