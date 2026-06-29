"""Guardrails — inbound and outbound middleware for the conversation agent."""
from __future__ import annotations

import re
from dataclasses import dataclass

from agent.core.models import ConversationRule

# ── PII patterns ────────────────────────────────────────────────────────────

_PII_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("AADHAAR", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("BANK_ACCT", re.compile(r"\b\d{9,18}\b")),
    ("PHONE", re.compile(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b")),
]

# ── Scope keywords (things we CAN talk about) ──────────────────────────────

_IN_SCOPE_KEYWORDS = {
    "loan", "paise", "paisa", "fund", "capital", "amount", "lakh", "crore",
    "business", "order", "stock", "inventory", "invoice", "payment", "EMI",
    "emi", "gst", "tax", "machine", "equipment", "cash", "kaam", "dhandha",
    "vyapaar", "udhar", "karz", "rin", "byaj", "interest", "rate", "bank",
    "rupee", "rupaye", "rs", "inr", "haan", "nahi", "yes", "no", "ok",
    "theek", "accha", "hello", "namaste", "hi", "help", "madad",
    "helo", "kaise", "kitna", "kab", "kyun", "kya",
    "mahine", "hafte", "din", "week", "month", "day", "jaldi",
    "chahiye", "zaroorat", "dena", "lena", "milega", "hoga",
}

# ── Jargon words the agent must never use ───────────────────────────────────

_JARGON = {
    "collateral", "invoice discounting", "tenure", "disbursement", "ocen",
    "nbfc", "processing fee", "interest rate spread", "credit guarantee",
    "product network", "underwriting", "amortization", "securitization",
    "lien", "hypothecation", "moratorium",
}


@dataclass
class ScopeResult:
    allowed: bool
    reason: str = ""


def redact_pii(text: str) -> str:
    """Mask PII patterns before sending to LLM."""
    result = text
    for label, pattern in _PII_PATTERNS:
        result = pattern.sub(f"[{label}_MASKED]", result)
    return result


def check_scope(text: str) -> ScopeResult:
    """Check if user message is within loan/business scope.

    Very lenient: passes short messages (conversational turns like
    answers to agent's questions), anything with a loan/business keyword,
    and anything with Hindi/Devanagari content (likely answering in context).
    Only blocks clearly off-topic long English messages.
    """
    lower = text.lower().strip()

    if len(lower) < 40:
        return ScopeResult(allowed=True)

    if re.search(r"[ऀ-ॿ]", text):
        return ScopeResult(allowed=True)

    words = set(re.findall(r"[a-zA-Zऀ-ॿ]+", lower))
    if words & _IN_SCOPE_KEYWORDS:
        return ScopeResult(allowed=True)

    return ScopeResult(
        allowed=False,
        reason="off_topic",
    )


def check_jargon(response: str) -> list[str]:
    """Return list of jargon words found in the response."""
    lower = response.lower()
    return [j for j in _JARGON if j in lower]


def check_single_question(response: str) -> bool:
    """Check if response contains at most one question mark."""
    return response.count("?") <= 1


def enforce_outbound_rules(
    response: str,
    rules: list[ConversationRule],
    ground_truth: dict | None = None,
) -> tuple[str, list[str]]:
    """Run outbound guardrails. Returns (response, list_of_violations).

    Does NOT modify the response — caller decides what to do with violations.
    """
    violations: list[str] = []

    for rule in rules:
        if rule.id == "no_jargon" and rule.enforcement == "hard":
            found = check_jargon(response)
            if found:
                violations.append(f"jargon_used: {', '.join(found)}")

        elif rule.id == "one_question" and rule.enforcement == "hard":
            if not check_single_question(response):
                violations.append("multiple_questions")

        elif rule.id == "no_promises" and rule.enforcement == "hard":
            lower = response.lower()
            promise_phrases = [
                "guaranteed", "pakka milega", "definitely approved",
                "zaroor milega", "100%", "guarantee",
            ]
            for phrase in promise_phrases:
                if phrase in lower:
                    violations.append(f"promise_made: {phrase}")
                    break

    return response, violations
