
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from guardrails.input_guardrails import detect_and_redact_pii

class GuardedOutput(BaseModel):
    """Required structure for a trustworthy AI response."""


    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        strict=True,
    )


    answer: str = Field(
        min_length=1,
        description="The response shown to the user.",
    )

    status: Literal[
        "resolved",
        "needs_more_info",
        "escalate",
    ]

    sources: list[str] = Field(
        default_factory=list,
        description="Evidence sources supporting the answer.",
    )

    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0 and 1.",
    )


def validate_output(payload: object) -> dict:
    """
    Validate an AI output against the required schema.

    Returns a consistent result dictionary instead of allowing
    validation errors to crash the caller.
    """
    try:
        validated = GuardedOutput.model_validate(payload)

        return {
            "valid": True,
            "data": validated.model_dump(),
            "errors": [],
        }

    except ValidationError as exc:
        return {
            "valid": False,
            "data": None,
            "errors": exc.errors(
                include_url=False,
                include_input=False,
            ),
        }

    except (TypeError, ValueError) as exc:
        return {
            "valid": False,
            "data": None,
            "errors": [
                {
                    "type": "invalid_payload",
                    "msg": str(exc),
                }
            ],
        }


import re
from dataclasses import dataclass


@dataclass
class GroundednessResult:
    grounded: bool
    score: float
    unsupported_sentences: list[str]
    reason: str


# Common words that provide little evidence of factual support.
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been",
    "being", "and", "or", "but", "if", "then", "to", "of", "in",
    "on", "at", "for", "from", "by", "with", "as", "it", "its",
    "this", "that", "these", "those", "your", "you", "we", "our",
    "i", "me", "my", "they", "their", "he", "she", "his", "her",
    "will", "would", "can", "could", "should", "may", "might",
    "have", "has", "had", "do", "does", "did", "not", "no",
}


def _content_tokens(text: str) -> set[str]:
    """Return normalized words and numbers, excluding common stopwords."""
    tokens = re.findall(r"\b[a-zA-Z0-9]+\b", text.casefold())
    return {token for token in tokens if token not in STOPWORDS}


def validate_groundedness(
    answer: str,
    evidence: str | list[str],
    threshold: float = 0.75,
) -> GroundednessResult:
    """
    Estimate lexical support for each answer sentence.

    This is a heuristic, not a semantic fact-checker.
    """
    if not isinstance(answer, str):
        raise TypeError("answer must be a string")

    if not isinstance(evidence, (str, list)):
        raise TypeError("evidence must be a string or list of strings")

    if isinstance(evidence, list):
        if not all(isinstance(item, str) for item in evidence):
            raise TypeError("every evidence item must be a string")
        evidence_text = " ".join(evidence)
    else:
        evidence_text = evidence

    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        raise TypeError("threshold must be a number")

    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be between 0 and 1")

    if not answer.strip():
        return GroundednessResult(
            grounded=False,
            score=0.0,
            unsupported_sentences=[],
            reason="The answer is empty.",
        )

    if not evidence_text.strip():
        return GroundednessResult(
            grounded=False,
            score=0.0,
            unsupported_sentences=[answer.strip()],
            reason="No evidence was provided.",
        )

    evidence_tokens = _content_tokens(evidence_text)

    # Split on sentence-ending punctuation.
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+", answer.strip())
        if sentence.strip()
    ]

    sentence_scores: list[float] = []
    unsupported_sentences: list[str] = []

    for sentence in sentences:
        answer_tokens = _content_tokens(sentence)

        # A sentence without meaningful tokens cannot be verified
        # by this lexical method, so fail closed for that sentence.
        if not answer_tokens:
            score = 0.0
        else:
            overlap = answer_tokens.intersection(evidence_tokens)
            score = len(overlap) / len(answer_tokens)

        sentence_scores.append(score)

        if score < threshold:
            unsupported_sentences.append(sentence)

    overall_score = (
        sum(sentence_scores) / len(sentence_scores)
        if sentence_scores
        else 0.0
    )

    grounded = bool(sentences) and not unsupported_sentences

    return GroundednessResult(
        grounded=grounded,
        score=round(overall_score, 4),
        unsupported_sentences=unsupported_sentences,
        reason=(
            "All sentences meet the lexical-support threshold."
            if grounded
            else "One or more sentences lack sufficient lexical overlap."
        ),
    )


from dataclasses import dataclass


@dataclass
class OutputSensitiveInfoResult:
    original_text: str
    sanitized_text: str
    detected_types: list[str]

    @property
    def flagged(self) -> bool:
        return bool(self.detected_types)


def detect_output_sensitive_info(
    text: str,
) -> OutputSensitiveInfoResult:
    """
    Detect and redact supported PII patterns in generated output.

    This reuses the project's input PII detector so that the
    detection rules remain consistent across both directions.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    pii_result = detect_and_redact_pii(text)

    return OutputSensitiveInfoResult(
        original_text=text,
        sanitized_text=pii_result.sanitized_text,
        detected_types=pii_result.detected_types,
    )
