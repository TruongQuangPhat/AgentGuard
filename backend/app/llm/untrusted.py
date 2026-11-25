"""Untrusted text in prompts of AgentGuard's own LLMs (judge, parser): CLAUDE.md invariant 5.

Every untrusted string is escaped (`&`, `<`, `>`, `"`) and wrapped in a delimiter tag whose
name carries a random nonce generated per request, e.g.
`<untrusted_content_9f2c1a7b ref="product:...">...</untrusted_content_9f2c1a7b>`. Since `<` and
`>` never survive escaping, content cannot open or close a tag, whatever the nonce.

Quotes the model copies from escaped content are compared after `html.unescape`, Unicode NFC
and whitespace collapsing (`normalize_for_match`), on both sides.
"""

import html
import secrets
import unicodedata

TAG_PREFIX = "untrusted_content_"


def new_nonce() -> str:
    """8 hex characters, fresh for every request."""
    return secrets.token_hex(4)


def escape_untrusted(text: str) -> str:
    """Escape `&`, `<`, `>` and `"` (also used for attribute values such as `ref`)."""
    return html.escape(text, quote=True).replace("&#x27;", "'")


def tag_name(nonce: str) -> str:
    return f"{TAG_PREFIX}{nonce}"


def wrap_untrusted(nonce: str, content: str, **attributes: str) -> str:
    """One delimited, escaped block. Attribute values are escaped too."""
    name = tag_name(nonce)
    attrs = "".join(f' {key}="{escape_untrusted(value)}"' for key, value in attributes.items())
    return f"<{name}{attrs}>\n{escape_untrusted(content)}\n</{name}>"


def normalize_for_match(text: str) -> str:
    """Unescape, NFC, collapse whitespace: how quotes and contents are compared."""
    return " ".join(unicodedata.normalize("NFC", html.unescape(text)).split())
