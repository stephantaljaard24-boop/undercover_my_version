"""Two texts as lines marked added, removed or unchanged."""

from difflib import SequenceMatcher

from backend.version_models import Change, DiffLine


def marked(change: Change, lines: list[str]) -> list[DiffLine]:
    return [DiffLine(change=change, text=line) for line in lines]


def compare(before: str, after: str) -> list[DiffLine]:
    """Every line of both texts, in order, with what became of it."""
    old, new = before.splitlines(), after.splitlines()
    matcher = SequenceMatcher(a=old, b=new, autojunk=False)
    lines: list[DiffLine] = []
    for kind, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if kind == "equal":
            lines += marked("same", old[old_from:old_to])
        else:
            # A replaced stretch has lines on both sides, and the others on one.
            lines += marked("removed", old[old_from:old_to])
            lines += marked("added", new[new_from:new_to])
    return lines
