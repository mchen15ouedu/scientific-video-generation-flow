"""Sample Idea Inbox content shared by the tests."""

SAMPLE_INBOX = """\
# Idea Inbox

<!-- One Idea per paragraph, with a blank line between Ideas.
     Lines starting with "> pipeline:" are written by the pipeline. -->

Why do rivers meander instead of running straight?

Saw a video of sinkholes opening near the Dead Sea.
What's going on there?

My cat knocked over a glass today.
"""


def decide_sample_ideas(workspace):
    """Apply Claude-style decisions to the three sample Ideas: two Productions, one Parked."""
    rivers, sinkholes, cat = (idea["id"] for idea in workspace.new_ideas())
    return workspace.apply(
        {
            "productions": [
                {"question": "Why do rivers meander?", "ideas": [rivers]},
                {"question": "Why are sinkholes opening around the Dead Sea?", "ideas": [sinkholes]},
            ],
            "parked": [{"idea": cat, "reason": "Not a science question."}],
        }
    )


def handle_sample_inbox(workspace):
    """Write the sample Inbox and pick it up: P001, P002, and one Parked Idea."""
    workspace.write_inbox(SAMPLE_INBOX)
    return decide_sample_ideas(workspace)
