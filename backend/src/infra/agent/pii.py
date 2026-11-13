"""What may reach the model: no full register number (protected attributes: see tools/_common.result).

Tools already work with `register_masked` only; this is the last guard on every payload (user text, tool
results) before it is checkpointed or sent to Claude.
"""

import re
from typing import Any

from langchain_core.messages import BaseMessage

from src.domain.shared.register import mask_register

# Same shape as src.domain.shared.register.REGISTER_RE, unanchored (it may sit inside a sentence).
REGISTER_IN_TEXT = re.compile(r"[А-ЯЁӨҮа-яёөү]{2}\d{8}(?!\d)")


def scrub_text(text: str) -> str:
    return REGISTER_IN_TEXT.sub(lambda m: mask_register(m.group(0).upper()), text)


def scrub_message(message: BaseMessage) -> BaseMessage:
    """A copy with every text part scrubbed (the same object when nothing changed)."""
    content = message.content
    if isinstance(content, str):
        clean = scrub_text(content)
        return message if clean == content else message.model_copy(update={"content": clean})
    changed = False
    blocks: list[Any] = []
    for block in content:
        if isinstance(block, str):
            new: Any = scrub_text(block)
        elif isinstance(block, dict) and isinstance(block.get("text"), str):
            new = {**block, "text": scrub_text(block["text"])}
        else:
            new = block
        changed = changed or new != block
        blocks.append(new)
    return message.model_copy(update={"content": blocks}) if changed else message
