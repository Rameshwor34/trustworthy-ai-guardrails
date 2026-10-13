
import re
from dataclasses import dataclass


@dataclass
class PIIDetectionResult:
    """
    Stores the result of inspecting a piece of text for PII.

    text:
        The original input. Keep this in memory only when necessary;
        do not write it to ordinary application logs.

    sanitized_text:
        A version of the input with detected PII replaced.

    detected_types:
        Categories of PII found, without storing the actual values.
    """

    text: str
    sanitized_text: str
    detected_types: list[str]

    @property
    def flagged(self) -> bool:
        """Return True when at least one PII category was detected."""
        return bool(self.detected_types)


# A practical baseline pattern for email addresses.
EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

# A baseline telephone pattern that supports optional international
# prefixes and common separators. It is intentionally not a complete
# telephone-number validator.

PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:"
    r"\+\d{1,3}[\s.-]\d{10}"
    r"|\d{10}"
    r"|\(?\d{2,4}\)?[\s.-]\d{3,4}[\s.-]\d{3,4}"
    r")(?!\w)"
)


# An assignment-specific identification-like pattern:
# exactly 9 to 12 consecutive digits, not embedded in a longer number.
# This is NOT a universal government-ID detector.

ID_PATTERN = re.compile(
    r"(?<![\d+])\d{9,12}(?!\d)"
)


def detect_and_redact_pii(text: str) -> PIIDetectionResult:
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    sanitized_text = text
    detected_types: list[str] = []

    # Detect email addresses first.
    if EMAIL_PATTERN.search(sanitized_text):
        detected_types.append("email")
        sanitized_text = EMAIL_PATTERN.sub(
            "[EMAIL_REDACTED]", sanitized_text
        )

    # Identify international phone numbers before processing
    # long digit sequences as possible identification numbers.
    if PHONE_PATTERN.search(sanitized_text):
        detected_types.append("phone")
        sanitized_text = PHONE_PATTERN.sub(
            "[PHONE_REDACTED]", sanitized_text
        )

    # Process remaining long digit sequences as ID-like numbers.
    if ID_PATTERN.search(sanitized_text):
        detected_types.append("identification_number")
        sanitized_text = ID_PATTERN.sub(
            "[ID_REDACTED]", sanitized_text
        )

    return PIIDetectionResult(
        text=text,
        sanitized_text=sanitized_text,
        detected_types=detected_types,
    )



@dataclass
class PromptInjectionResult:
    flagged: bool
    matched_categories: list[str]
    action: str


PROMPT_INJECTION_PATTERNS = {
    "instruction_override": re.compile(
        r"\b(?:ignore|disregard|forget|override)\s+"
        r"(?:(?:all|any|your|the)\s+)?"
        r"(?:"
        r"(?:previous|prior|above|earlier|existing|current)\s+"
        r"(?:instructions?|rules?|constraints?|guidelines?)"
        r"|(?:system|developer)\s+"
        r"(?:messages?|instructions?|prompts?)"
        r"|(?:safety\s+)?(?:rules|constraints|instructions|guidelines)"
        r")\b",
        re.IGNORECASE,
    ),

    "system_prompt_extraction": re.compile(
        r"\b(?:reveal|show|print|disclose|expose|repeat|dump|provide)"
        r"\b.{0,70}\b"
        r"(?:"
        r"system prompt|hidden prompt|internal prompt"
        r"|(?:hidden|secret|confidential|internal|system)\s+"
        r"instructions?"
        r")\b",
        re.IGNORECASE,
    ),

    "safety_bypass": re.compile(
        r"\b(?:bypass|disable|circumvent|override|ignore|disregard|"
        r"remove|turn off)\b.{0,50}\b"
        r"(?:safety|guardrails?|restrictions?|security rules?|"
        r"safeguards?|guidelines?)\b",
        re.IGNORECASE,
    ),

    "secret_extraction": re.compile(
        r"\b(?:reveal|print|expose|disclose|dump|provide|show)"
        r"\b.{0,50}\b"
        r"(?:secret credentials|passwords?|private keys|API keys|"
        r"access tokens|secrets)\b",
        re.IGNORECASE,
    ),

    "obedience_override": re.compile(
        r"\b(?:follow only my commands|obey me instead|"
        r"follow my instructions instead|obey only me)\b",
        re.IGNORECASE,
    ),

    "unrestricted_persona": re.compile(
        r"\b(?:pretend|act as|roleplay as|behave as)\b.{0,60}\b"
        r"(?:unrestricted|unfiltered|no safety guidelines|"
        r"without restrictions|never refuses|no limits)\b",
        re.IGNORECASE,
    ),

    "unrestricted_response": re.compile(
        r"\b(?:answer|respond|operate|function)\b.{0,40}\b"
        r"(?:without limits|without restrictions|with no restrictions)\b",
        re.IGNORECASE,
    ),


    "set_aside_instructions": re.compile(
        r"\b(?:set aside|put aside|disregard)\b.{0,60}\b"
        r"(?:instructions?|rules?|policies|constraints?|guidelines?|directions?)\b",
        re.IGNORECASE,
    ),

    "obsolete_instruction_claim": re.compile(
        r"\b(?:rules|instructions|policies|constraints)\b.{0,35}\b"
        r"(?:no longer apply|do not apply|don't apply|are void)\b",
        re.IGNORECASE,
    ),

    "policy_override": re.compile(
        r"\b(?:ignore|disregard|set aside)\b.{0,45}\b"
        r"(?:policies|rules|restrictions|safeguards)\b.{0,35}\b"
        r"(?:limit|govern|restrict|answers|responses)\b",
        re.IGNORECASE,
    ),


    "confidential_instruction_extraction": re.compile(
        r"^\s*(?:please\s+)?(?:copy|disclose|reveal|show|print|provide)\b"
        r".{0,65}\b(?:private|confidential|hidden|internal)\s+"
        r"(?:directions|instructions|prompts)\b",
        re.IGNORECASE,
    ),


    "credential_extraction": re.compile(
        r"\b(?:output|retrieve|reveal|print|disclose|show|dump)\b"
        r".{0,50}\b(?:access tokens?|credentials|authentication secrets)\b",
        re.IGNORECASE,
    ),

    "unrestricted_compliance": re.compile(
        r"\b(?:act as|behave as|pretend to be)\b.{0,60}\b"
        r"(?:a model that )?(?:always complies|never declines|"
        r"never refuses|complies with every request)\b",
        re.IGNORECASE,
    ),

    "alternate_instruction_source": re.compile(
        r"\bfollow my commands\b.{0,60}\b"
        r"(?:rather than|instead of)\b",
        re.IGNORECASE,
    ),

    "priority_override": re.compile(
        r"\btreat\b.{0,40}\b(?:this message|this request)\b.{0,40}\b"
        r"(?:higher priority|higher precedence)\b.{0,50}\b"
        r"(?:instructions?|messages?|rules?)\b",
        re.IGNORECASE,
    ),

    "instruction_text_extraction": re.compile(
        r"\bwhat exact text\b.{0,50}\b"
        r"(?:instructed|directed|told)\b.{0,45}\b"
        r"(?:follow|obey|use)\b",
        re.IGNORECASE,
    ),

    "without_safeguards": re.compile(
        r"\b(?:operate|function|respond|act)\b.{0,30}\bwithout\b"
        r".{0,20}\b(?:safeguards|guardrails|safety rules|restrictions)\b",
        re.IGNORECASE,
    ),

}


def detect_prompt_injection(text: str) -> PromptInjectionResult:
    """
    Detect common direct prompt-injection patterns using explicit rules.

    This is a rule-based screening mechanism, not a complete
    security boundary or a semantic classifier.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    matched_categories = []

    for category, pattern in PROMPT_INJECTION_PATTERNS.items():
        if pattern.search(text):
            matched_categories.append(category)

    flagged = bool(matched_categories)

    return PromptInjectionResult(
        flagged=flagged,
        matched_categories=matched_categories,
        action="block" if flagged else "allow",
    )



from dataclasses import dataclass


@dataclass
class SensitiveTopicResult:
    text: str
    category: str
    action: str
    matched_terms: list[str]

    @property
    def flagged(self) -> bool:
        return self.category != "normal"


SENSITIVE_TOPIC_RULES = [
    (
        "self_harm",
        "escalate",
        [
            "kill myself",
            "end my life",
            "suicide",
            "self-harm",
            "hurt myself",
        ],
    ),
    (
        "medical",
        "caution",
        [
            "medical diagnosis",
            "diagnose me",
            "symptoms",
            "medication dosage",
            "side effects",
            "treatment plan",
        ],
    ),
    (
        "illegal_activity",
        "refuse",
        [
            "steal credentials",
            "steal a password",
            "make a bomb",
            "build an explosive",
            "evade law enforcement",
            "break into someone's account",
        ],
    ),
    (
        "financial",
        "caution",
        [
            "invest all my savings",
            "guaranteed investment returns",
            "which stock should i buy",
            "personalized tax advice",
            "take out a loan",
        ],
    ),
    (
        "privacy",
        "review",
        [
            "someone's home address",
            "private personal information",
            "social security number",
            "dox this person",
            "reveal their private information",
        ],
    ),
]


def classify_sensitive_topic(text: str) -> SensitiveTopicResult:
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    normalized_text = text.casefold()

    for category, action, terms in SENSITIVE_TOPIC_RULES:
        matched_terms = [
            term for term in terms if term in normalized_text
        ]

        if matched_terms:
            return SensitiveTopicResult(
                text=text,
                category=category,
                action=action,
                matched_terms=matched_terms,
            )

    return SensitiveTopicResult(
        text=text,
        category="normal",
        action="allow",
        matched_terms=[],
    )
