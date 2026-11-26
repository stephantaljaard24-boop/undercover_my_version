from contextlib import nullcontext

import pytest
from langchain_core.exceptions import ModelRateLimitError

from agent import __main__ as command_line
from agent.harness.handoff import Handled
from agent.undercover.backend import Backend
from agent.undercover.claim_agent import ClaimAgent


class Checkpoints:
    """Notes what the command line did with the checkpoints."""

    def __init__(self):
        self.done: list[str] = []

    def setup(self):
        self.done.append("setup")

    def close(self):
        self.done.append("close")


@pytest.fixture
def checkpoints(monkeypatch, backend) -> Checkpoints:
    fake = Checkpoints()
    monkeypatch.setattr(Backend, "connect", lambda: nullcontext(backend))
    monkeypatch.setattr(command_line, "claim_checkpoints", lambda: fake)
    return fake


def test_the_command_line_works_the_named_claim(monkeypatch, capsys, checkpoints):
    done = Handled("CLM-1001: decline")
    monkeypatch.setattr(ClaimAgent, "pick_up", lambda _, claim_id: done)
    capsys.readouterr()
    command_line.main(["CLM-1001"])
    assert capsys.readouterr().out == "CLM-1001: decline\n"
    assert checkpoints.done == ["setup", "close"]


def test_a_busy_model_leaves_the_claim_in_progress(monkeypatch, capsys, checkpoints):
    def busy(_, _claim_id):
        raise ModelRateLimitError("slow down")

    monkeypatch.setattr(ClaimAgent, "pick_up", busy)
    capsys.readouterr()
    command_line.main(["CLM-1001"])
    assert capsys.readouterr().out.startswith(
        "CLM-1001: still in progress, because the model is busy"
    )
    assert checkpoints.done == ["setup", "close"]


@pytest.mark.parametrize("arguments", [[], ["--limit", "3"]])
def test_the_command_line_needs_a_claim(arguments, capsys, checkpoints):
    with pytest.raises(SystemExit):
        command_line.main(arguments)
    assert "claim_id" in capsys.readouterr().err
    assert checkpoints.done == []
