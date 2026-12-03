"""chat2pdf — turn shared AI-chat links into faithful PDFs."""

from __future__ import annotations

__version__ = "1.1.0"

from .errors import ChatPDFError
from .models import Conversation, Message, Output, RenderOptions, Result

__all__ = [
    "ChatPDFError",
    "Conversation",
    "Message",
    "Output",
    "RenderOptions",
    "Result",
    "__version__",
]
