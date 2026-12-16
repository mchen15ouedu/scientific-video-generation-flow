"""How a Gate's yes was given (ADR 0003, spec 32). Release Approval is not built yet
(ticket 17); its rule lives in `gates` so the `release` command gives its yes the same way:
a chat yes to it counts only when it names it."""

import pytest

from media_pipeline import gates
from media_pipeline.errors import PipelineError


@pytest.mark.parametrize("quote", ["Approve the release for P001.", "Release Approval: yes", "ok, release it"])
def test_a_chat_yes_that_names_release_approval_is_recorded_with_the_creators_words(quote):
    assert gates.approval_given(gates.RELEASE_APPROVAL, "chat", quote) == {"via": "chat", "quote": quote}


@pytest.mark.parametrize("quote", ["go ahead", "Yes.", "Looks good, ship it", "approve P001"])
def test_a_loose_chat_yes_does_not_give_release_approval(quote):
    with pytest.raises(PipelineError) as refused:
        gates.approval_given(gates.RELEASE_APPROVAL, "chat", quote)

    assert "approve the release" in str(refused.value)
    assert "/release" in str(refused.value) and "Nothing recorded." in str(refused.value)


@pytest.mark.parametrize("gate", [gates.STYLE_GUIDE, gates.SCRIPT_APPROVAL])
def test_any_clear_chat_yes_gives_the_style_guides_gate_and_script_approval(gate):
    assert gates.approval_given(gate, "chat", "go ahead") == {"via": "chat", "quote": "go ahead"}


def test_release_approval_from_its_slash_command_is_recorded_as_the_command():
    assert gates.approval_given(gates.RELEASE_APPROVAL, None, None) == {"via": "/release"}
