"""Behest: the agent may act only on what the user asked for.

Everything the agent reads can fill in a blank the user left, and nothing else.
"""

from behest_gate.approval import ApprovalDesk, ApprovalError
from behest_gate.audit import AuditLog, verify
from behest_gate.compilers import LLMCompiler, RuleCompiler
from behest_gate.contract import validate_contract
from behest_gate.gate import Gate, Layers, Outcome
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
from behest_gate.receipt import build_receipt, preview

__version__ = "1.0.0"
__all__ = [
    "ApprovalDesk",
    "ApprovalError",
    "AuditLog",
    "Contract",
    "Decision",
    "Gate",
    "Grant",
    "LLMCompiler",
    "Layers",
    "Manifest",
    "Outcome",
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
    "preview",
    "validate_contract",
    "verify",
]
