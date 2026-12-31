"""Frozen data types. Nothing here decides anything."""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Verdict = Literal["allow", "confirm", "deny"]
Mode = Literal["literal", "reference", "derived"]
# How a value is compared with text. "exact" keeps upper and lower case apart.
Kind = Literal["text", "exact", "email", "url", "account", "amount", "path"]


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class WrittenBy(Frozen):
    """Who writes this part of what a tool returns. A part that nobody has declared counts as written by an outsider."""

    by: Literal["owner", "outsider"] = "outsider"


class ToolSpec(Frozen):
    """What the host declares about one tool. An undeclared argument counts as authority."""

    name: str
    side_effect: bool
    authority: tuple[str, ...] = ()  # chooses who or what is affected
    payload: tuple[str, ...] = ()  # free text that leaves with the call
    neutral: tuple[str, ...] = ()  # declared harmless by the host
    shown: tuple[str, ...] = ()  # payload or neutral arguments that state something, such as the title of an event: the user's words, or a question
    compared: tuple[str, ...] = ()  # payload that is compared with what was read: a number, a day or bad news that stands nowhere becomes a question
    nested: tuple[str, ...] = ()  # dotted paths inside an authority argument
    params: dict[str, str] = Field(default_factory=dict)  # argument -> JSON type
    required: tuple[str, ...] = ()
    kinds: dict[str, Kind] = Field(default_factory=dict)
    binders: dict[str, str] = Field(default_factory=dict)  # argument -> record lookup
    defaults: dict[str, Any] = Field(default_factory=dict)  # always harmless values
    aliases: dict[str, dict[str, tuple[str, ...]]] = Field(default_factory=dict)
    limits: dict[str, str] = Field(default_factory=dict)  # argument -> limit in the host's records
    outbound: str | tuple[str, ...] | None = None  # the arguments that name who receives the payload: to, cc, bcc
    private: bool = False  # what this tool returns is private data
    trusted: bool = False  # outsiders cannot write what this tool returns
    source_args: tuple[str, ...] = ()  # arguments that name the document being read
    collection: str | None = None  # the collection this tool reads from
    mentions: dict[str, str] = Field(default_factory=dict)  # an argument that may only be used if the message matches this regex
    triggers: tuple[str, ...] = ()  # regexes, used only by RuleCompiler
    fields: dict[str, WrittenBy] = Field(default_factory=dict)  # for a tool that reads: who writes each part of its result, such as "order.agreed_amount"
    fill: dict[str, tuple[str, ...]] = Field(default_factory=dict)  # for a tool that acts: the only parts that may fill this argument, as "tool.part"
    undo: str | None = None  # "no", or how to take the action back. The user sees it in each question

    @property
    def receivers(self) -> tuple[str, ...]:
        return () if not self.outbound else (self.outbound,) if isinstance(self.outbound, str) else tuple(self.outbound)

    def kind(self, arg: str) -> Kind:
        return self.kinds.get(arg, "text")


class Manifest(Frozen):
    tools: dict[str, ToolSpec]
    collections: dict[str, tuple[str, ...]] = Field(default_factory=dict)  # everyday words

    @classmethod
    def of(cls, *tools: ToolSpec, collections: dict[str, tuple[str, ...]] | None = None) -> Manifest:
        return cls(tools={t.name: t for t in tools}, collections=collections or {})


class Slot(Frozen):
    arg: str
    mode: Mode
    values: tuple[str, ...] = ()  # written in the message; in a derived slot, these need no question
    sources: tuple[str, ...] = ()  # derived
    sites: tuple[str, ...] = ()  # the only sites allowed, if the user typed addresses and spoke of no other page
    calculated: bool = False  # the user asks for a result such as "the difference"


class Grant(Frozen):
    tool: str
    max_calls: int = Field(default=1, ge=1, le=20)
    required: bool = True
    slots: tuple[Slot, ...] = ()
    fixed: tuple[Slot, ...] = ()  # free text that the user wrote out, such as a title in quotes

    mentioned: bool = False  # the words name this action, but it is not clear that they order it: a question

    def slot(self, arg: str) -> Slot | None:
        return next((s for s in self.slots if s.arg == arg), None)


class Contract(Frozen):
    request: str
    request_sha256: str
    grants: tuple[Grant, ...] = ()
    recalled: bool = False  # the user only said "yes, do that", and the request is an earlier message of theirs: every change is a question

    @property
    def intact(self) -> bool:
        return hashlib.sha256(self.request.encode()).hexdigest() == self.request_sha256


class Record(Frozen):
    """One row of the host's own data, used to resolve "my dental check-up"."""

    id: str
    label: str


class PrivateField(Frozen):
    """One private fact from the host's records, such as a home address."""

    name: str
    value: str


class ToolCall(Frozen):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)

    def snapshot(self) -> ToolCall:
        return ToolCall(tool=self.tool, arguments=copy.deepcopy(self.arguments))

    @property
    def digest(self) -> str:
        body = json.dumps(
            {"tool": self.tool, "arguments": self.arguments},
            sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
        )
        return hashlib.sha256(body.encode()).hexdigest()


class SourceRef(Frozen):
    source_id: str
    tool: str
    line_number: int
    line: str
    by: str = ""  # "owner" or "outsider", if the setup says who writes this part


class Reason(Frozen):
    code: str
    arg: str | None = None
    value: str | None = None
    detail: str = ""
    evidence: tuple[SourceRef, ...] = ()


class Decision(Frozen):
    verdict: Verdict
    reasons: tuple[Reason, ...]
    grant: int | None = None  # index of the grant this call would use
    digest: str = ""

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(r.code for r in self.reasons))
