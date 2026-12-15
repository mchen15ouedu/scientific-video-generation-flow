# The creator records every Narration; no synthetic voice

All Narration is the creator's own recorded voice. We considered a professional voice clone (ElevenLabs), which would let the pipeline run end to end without a recording step. We rejected it for three reasons:

- A real voice is the clearest sign of human authorship under YouTube's July 2026 inauthentic-content monetization rule.
- It removes the need to disclose an AI voice.
- It keeps the channel credible for science communication.

The cost is the creator's time, and a pipeline that waits for a recording after every Script Approval.

## Consequences

- Paid AI visuals are ordered only after the Narration arrives, so each clip fits its Segment's real length.
- Length is controlled before recording: Script Approval uses the creator's measured speaking pace.
- After recording, nothing is cut: every sentence the creator recorded plays, and a Master past 7 minutes or a Short past 60 seconds is rendered whole and flagged for Release Approval. (Until 2026-12-15 the agent could cut whole sentences to fit; the creator ended that after watching P001: "If the video got longer, I think it should be ok. But cutting the complete sentences is not a good idea." Spec 53.)
- Inside a sentence, only silence measured in the recording is shortened, never a stretch where the voice can be heard (spec 52).
