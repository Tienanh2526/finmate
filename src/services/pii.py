"""PDPA-oriented PII masking, applied to free text right before it enters an LLM
prompt or an LLM tool-result string — never to what the user's own UI displays.

Transaction descriptions/notes are free text (bank statement lines, user-typed
notes) that can carry phone numbers, national ID numbers, or card/account numbers.
Redacting those before the text reaches the LLM keeps the app's own AI processing
compliant even though the owning user can still see their real, unmasked data
everywhere in the UI/API — masking happens only at the LLM boundary.
"""

import re

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# 9+ consecutive digits covers Vietnamese phone numbers (10), old CMND (9),
# new CCCD (12), and bank card/account numbers (13-19) in one pass — nothing
# in a transaction description legitimately needs a bare 9+ digit run to be
# readable by the classifier (merchant names are alphabetic, not numeric).
_DIGIT_RUN_RE = re.compile(r"\d{9,}")


def mask_pii(text: str | None) -> str | None:
    """Redact emails and long digit runs (phone/ID/card/account numbers). Returns
    the input unchanged if it's None/empty; never mutates the caller's string."""
    if not text:
        return text
    masked = _EMAIL_RE.sub("[EMAIL]", text)
    masked = _DIGIT_RUN_RE.sub("[REDACTED-ID]", masked)
    return masked
