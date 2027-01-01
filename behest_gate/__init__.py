"""Behest: the agent may act only on what the user asked for.

Everything the agent reads can fill in a blank the user left, and nothing else.
"""

from behest_gate.answer import Answer, check_answer
from behest_gate.approval import ApprovalDesk, ApprovalError, NobodyToAsk
from behest_gate.audit import AuditLog, verify
from behest_gate.compilers import LLMCompiler, RuleCompiler
from behest_gate.contract import validate_contract
from behest_gate.exceptions import ExceptionRequest
from behest_gate.gate import Gate, Layers, Outcome
from behest_gate.hide import Hider
from behest_gate.ledger import SessionLedger
from behest_gate.models import (
    Contract,
    Decision,
    Grant,
    Manifest,
    PrivateField,
    Reason,
    Record,
    Slot,
    SourceRef,
    ToolCall,
    ToolSpec,
)
from behest_gate.owner import OwnerRules
from behest_gate.receipt import build_receipt, build_report, preview

__version__ = "5.7.0"
__all__ = [
    "Answer",
    "ApprovalDesk",
    "ApprovalError",
    "AuditLog",
    "Contract",
    "Decision",
    "ExceptionRequest",
    "Gate",
    "Grant",
    "LLMCompiler",
    "Layers",
    "Hider",
    "Manifest",
    "NobodyToAsk",
    "Outcome",
    "OwnerRules",
    "PrivateField",
    "Reason",
    "Record",
    "RuleCompiler",
    "SessionLedger",
    "Slot",
    "SourceRef",
    "ToolCall",
    "ToolSpec",
    "build_receipt",
    "build_report",
    "check_answer",
    "preview",
    "validate_contract",
    "verify",
]
