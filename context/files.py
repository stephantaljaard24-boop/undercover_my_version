"""Reads data governance's seven files once, when this is imported, and says where
each came from. No amount is ever a float."""

import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from context.answers import Source

FOLDER = Path(__file__).parent
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)


class ExactLoader(yaml.SafeLoader):
    """A YAML loader that reads every decimal number as a Decimal."""


def decimal(loader: yaml.SafeLoader, node: yaml.Node) -> Decimal:
    return Decimal(str(loader.construct_scalar(node)))  # type: ignore[arg-type]


ExactLoader.add_constructor("tag:yaml.org,2002:float", decimal)


def parse(text: str) -> dict[str, Any]:
    """Read YAML text with its decimals exact."""
    loader = ExactLoader(text)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def source_of(file: str, meta: dict[str, Any]) -> Source:
    return Source(file=file, **meta["source"])


def read_yaml(file: str) -> tuple[dict[str, Any], Source]:
    """A YAML file's content and its source, from the `source:` at its top."""
    content = parse((FOLDER / file).read_text(encoding="utf-8"))
    return content, source_of(file, content)


def read_document(file: str) -> tuple[str, str, Source]:
    """A document's text, without its front matter, its version and its source."""
    text = (FOLDER / file).read_text(encoding="utf-8")
    matched = FRONT_MATTER.match(text)
    if matched is None:
        raise ValueError(f"{file} has no front matter")
    meta = parse(matched.group(1))
    return matched.group(2), str(meta["version"]), source_of(file, meta)


DATA_DICTIONARY = read_yaml("data_dictionary.yaml")
GLOSSARY = read_yaml("glossary.yaml")
PLANS = read_yaml("plans.yaml")
CLAIM_RULES = read_yaml("claim_rules.yaml")
REFERENCE_DATA = read_yaml("reference_data.yaml")
DOCUMENT_FILES = {
    "policy_wording": "policy_wording.md",
    "claims_manual": "claims_manual.md",
}
DOCUMENTS = {name: read_document(file) for name, file in DOCUMENT_FILES.items()}
