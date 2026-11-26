import argparse
import sys
from contextlib import closing

from dotenv import load_dotenv

from agent.harness.model import BUSY
from agent.undercover.backend import Backend
from agent.undercover.checkpoints import claim_checkpoints
from agent.undercover.claim_agent import ClaimAgent


def main(argv: list[str]) -> None:
    """Work the claim named on the command line."""
    parser = argparse.ArgumentParser(prog="agent")
    parser.add_argument("claim_id", help="the claim to work, such as CLM-1001")
    claim_id = parser.parse_args(argv).claim_id
    with Backend.connect() as backend, closing(claim_checkpoints()) as checkpoints:
        checkpoints.setup()
        try:
            print(ClaimAgent(backend, checkpoints).pick_up(claim_id).line)
        except BUSY as error:
            print(
                f"{claim_id}: still in progress, because the model is busy "
                f"({type(error).__name__}). Run it again to carry on."
            )


if __name__ == "__main__":
    load_dotenv(override=True)
    main(sys.argv[1:])
