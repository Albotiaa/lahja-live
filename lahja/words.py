"""The word type shared by the engine, the cleaner and the evaluation.

This is the interface between Sub-system 1 and Sub-system 2 in the report
(Section 3): {stream id, word id, text, state, start time, end time, probability}.
Times are in seconds of stream audio, measured from the first sample the
server received for that stream.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    prob: float

    def shifted(self, offset: float) -> "Word":
        return Word(self.text, self.start + offset, self.end + offset, self.prob)

    def to_dict(self) -> dict:
        return asdict(self)
