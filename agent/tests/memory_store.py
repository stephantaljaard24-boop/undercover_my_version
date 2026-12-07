"""A stand-in for the AgentCore Memory store: the same put and search, nothing else."""

from datetime import UTC, datetime

from langchain_core.messages import BaseMessage
from langgraph.store.base import BaseStore, PutOp, Result, SearchItem, SearchOp


class StandInStore(BaseStore):
    """Keeps what is put, and searches the memory records it was given.

    `records` are (namespace of the record, text) pairs, as AgentCore's processing
    would make from earlier events. A search finds those under its path.
    """

    def __init__(
        self, records: list[tuple[str, str]] | None = None, down: bool = False
    ):
        self.records = records or []
        self.down = down
        self.puts: list[tuple[tuple[str, ...], str, BaseMessage]] = []
        self.searches: list[tuple[tuple[str, ...], str | None]] = []

    def batch(self, ops):
        results: list[Result] = []
        for op in ops:
            if self.down:
                raise ConnectionError("the memory can't be reached")
            if isinstance(op, PutOp):
                assert op.value is not None
                self.puts.append((op.namespace, op.key, op.value["message"]))
                results.append(None)
            elif isinstance(op, SearchOp):
                self.searches.append((op.namespace_prefix, op.query))
                path = "/" + "/".join(op.namespace_prefix)
                now = datetime.now(UTC)
                results.append(
                    [
                        SearchItem(
                            op.namespace_prefix,
                            f"record-{n}",
                            {"content": text, "namespaces": [namespace]},
                            now,
                            now,
                        )
                        for n, (namespace, text) in enumerate(self.records)
                        if namespace.startswith(path)
                    ]
                )
            else:
                raise NotImplementedError(type(op))
        return results

    async def abatch(self, ops):
        raise NotImplementedError

    def texts(self) -> list[str]:
        """What was put, as the text of each message."""
        return [str(message.content) for _, _, message in self.puts]
