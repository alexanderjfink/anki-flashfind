"""Utility functions for FlashFind for Anki."""

import re
from html import unescape


def strip_html(html_text: str) -> str:
    """Strip HTML tags and decode entities from Anki field text."""
    if not html_text:
        return ""

    # Replace <br>, <br/>, <br /> with newlines
    text = re.sub(r'<br\s*/?>', '\n', html_text, flags=re.IGNORECASE)

    # Replace <div>, <p>, <li> etc with newlines
    text = re.sub(r'</(div|p|li|tr|h[1-6])>', '\n', text, flags=re.IGNORECASE)

    # Remove all remaining HTML tags
    text = re.sub(r'<[^>]+>', '', text)

    # Decode HTML entities
    text = unescape(text)

    # Collapse multiple whitespace
    text = ' '.join(text.split())

    return text.strip()


def strip_cloze(text: str) -> str:
    """Remove Anki cloze syntax {{c1::answer::hint}} -> answer."""
    if not text:
        return ""
    # Match {{cN::content::hint}} or {{cN::content}}
    # Group 1 captures the actual cloze content
    text = re.sub(r'\{\{c\d+::(.*?)(?:::[^}]*)?\}\}', r'\1', text, flags=re.DOTALL)
    # Also handle nested/simple cases by running twice
    text = re.sub(r'\{\{c\d+::(.*?)(?:::[^}]*)?\}\}', r'\1', text, flags=re.DOTALL)
    return text


def clean_field(text: str) -> str:
    """Full field cleaning: HTML + cloze + normalize."""
    text = strip_html(text)
    text = strip_cloze(text)
    # Collapse whitespace again after cloze stripping
    text = ' '.join(text.split())
    return text.strip()


def make_excerpt(text: str, query: str, max_length: int = 80) -> str:
    """Create a short excerpt around the first match of query in text."""
    if not text:
        return ""

    query_lower = query.lower()
    text_lower = text.lower()

    # Try to find the full query
    idx = text_lower.find(query_lower)

    if idx == -1:
        # Try individual words
        words = query_lower.split()
        for word in words:
            if len(word) < 2:
                continue
            idx = text_lower.find(word)
            if idx != -1:
                break

    if idx == -1:
        # No match found, return beginning
        if len(text) <= max_length:
            return text
        return text[:max_length].rstrip() + "..."

    # Build excerpt around match
    context = max_length // 2
    start = max(0, idx - context)
    end = min(len(text), idx + len(query) + context)

    excerpt = text[start:end]

    if start > 0:
        excerpt = "..." + excerpt
    if end < len(text):
        excerpt = excerpt + "..."

    return excerpt


def truncate_text(text: str, max_length: int = 60) -> str:
    """Truncate text to max_length with ellipsis."""
    if len(text) <= max_length:
        return text
    return text[:max_length].rstrip() + "..."
