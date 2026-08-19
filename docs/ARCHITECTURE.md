# FlashFind Architecture

This document describes how FlashFind works internally. It is intended for developers who want to understand or modify the codebase.

## Overview

FlashFind is an Anki add-on that provides fast fuzzy search across all notes in a collection. It consists of four main subsystems:

1. **Index Builder** — reads the collection and builds an in-memory searchable index
2. **Search Engine** — ranks notes against a query using a three-tier algorithm
3. **Search Modal** — floating UI for entering queries and displaying results
4. **HTTP API** — optional localhost REST server for external integration

## Data Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Anki       │────▶│  Index      │────▶│  Search     │
│  Collection │     │  Builder    │     │  Engine     │
└─────────────┘     └─────────────┘     └──────┬──────┘
                                                │
                       ┌────────────────────────┼────────────────────────┐
                       ▼                        ▼                        ▼
                ┌─────────────┐          ┌─────────────┐          ┌─────────────┐
                │ Search Modal│          │ HTTP API    │          │ Preferences │
                │ (UI)        │          │ (REST)      │          │ (Settings)  │
                └─────────────┘          └─────────────┘          └─────────────┘
```

## Index Builder (`search_index.py`)

### Why Main-Thread Only?

Anki's `Collection` object (`mw.col`) is **not thread-safe**. Accessing it from a background `QThread` causes undefined behavior — in practice, this manifests as partial or corrupted data (e.g., only indexing notes from one deck).

FlashFind builds the index **synchronously on the main thread**. For a typical 10–20k note collection, this takes < 1 second and does not block the UI perceptibly.

### Index Structure

Each indexed note is stored as:

```python
{
    'nid': 1781805823917,
    'fields': {
        'Text': 'Integrating AI into ... the field of the possible ...',
        'Back Extra': 'Source: https://...',
    },
    'field_names': ['Text', 'Back Extra'],
    'deck': 'Evergreen',
    'tags': ['philosophy'],
    'notetype': 'Cloze',
}
```

### Field Lists

After indexing, the builder creates per-field lists for fast batch fuzzy matching:

```python
field_lists = {
    'Text': [(nid1, '...text...'), (nid2, '...text...'), ...],
    'Back Extra': [(nid1, '...text...'), ...],
}
```

These are used by the fuzzy search phase to call `rapidfuzz.process.extract()` on all values of a single field at once.

### Text Cleaning Pipeline

Raw Anki field text goes through three transformations before indexing:

1. **HTML Stripping** (`utils.strip_html`)
   - `<br>` → newline
   - `</div>`, `</p>` → newline
   - All remaining tags removed
   - HTML entities decoded (`&amp;` → `&`)

2. **Cloze Stripping** (`utils.strip_cloze`)
   - `{{c1::possible}}` → `possible`
   - `{{c2::answer::hint}}` → `answer`
   - Runs twice to handle nested syntax

3. **Whitespace Normalization**
   - Collapse multiple spaces/newlines to single spaces

## Search Engine (`search_engine.py`)

### Three-Tier Algorithm

FlashFind does not sort all results by a single score. Instead, results are strictly grouped into tiers. A note in Tier 1 always outranks every note in Tier 2, which always outranks every note in Tier 3.

This is enforced by adding a large constant bonus to each tier:

```python
PHRASE_BONUS = 1000
PROXIMITY_BONUS = 500
FUZZY_BONUS = 0
```

Even the weakest Tier 1 match (score ~1050) outranks the strongest Tier 2 match (score ~600).

### Tier 1 — Phrase/Substring Search

Scans **every note, every field** directly for:
- Exact match (`field_text.lower() == query.lower()`)
- Prefix match (`field_text.startswith(query)`)
- Substring match (`query in field_text`)

Also checks **progressively shorter prefixes** of the query. For a 5-word query, it checks all 5 words, then the first 4, then 3, then 2. This catches partial phrase matches even when the full query isn't present verbatim.

**Quoted phrases** (`"field of the possible"`) are extracted by `_parse_query()` and checked separately. An exact quoted-phrase match inside a field gets a massive score boost (~250+), ensuring it rises to the top.

### Tier 2 — Multi-Word Proximity Search

Requires **at least 2 query words** (length ≥ 2) to appear in the **same field**. Uses a sliding window over token positions to find the tightest cluster of matched words.

**Single-word matches are rejected** — this is the key defense against a note containing just `"possible"` outranking a note with `"field of the possible"`.

Scoring formula:
```
score = 20 + (coverage * 50) + proximity_bonus
```
- `coverage` = fraction of query words matched
- `proximity_bonus` = `max(0, 40 - window_size)` — smaller word cluster = higher score

### Tier 3 — Fuzzy Fallback

Uses RapidFuzz `process.extract()` with `token_set_ratio` scorer. Score cutoff = 45. Extra penalty for very short text against long queries.

Only runs on notes not already found in Tiers 1–2.

### Field Weighting

Each tier applies a field weight multiplier:
- First field (usually "Front"): `first_field_weight` (default 2.0×)
- Other fields: `other_field_weight` (default 1.0×)

This is configurable in Preferences.

## Search Modal (`search_modal.py`)

### Frameless Floating Window

The modal is a `QDialog` with:
- `Qt.WindowType.FramelessWindowHint` — no window chrome
- `Qt.WindowType.WindowStaysOnTopHint` — stays above other windows
- `Qt.WindowType.Tool` — not shown in the taskbar/dock

### Keyboard Navigation

| Key | Action |
|-----|--------|
| `↑` / `↓` | Move selection |
| `Enter` | Open selected note (default browser action) |
| `Ctrl+Enter` | Open selected note (secondary browser action) |
| `Esc` | Close modal |

Shortcuts are registered as `QShortcut` objects on the modal itself.

### Debounced Search

The search is triggered 150ms after the user stops typing, using a `QTimer` with `setSingleShot(True)`. This prevents running a search on every keystroke.

## Global Hotkey (`__init__.py`)

### Problem

`QShortcut` parented to `mw` (the main window) only receives key events when the main window has focus. When the Card Browser or Reviewer is open, those windows have focus and the shortcut is inactive.

### Solution: QApplication Event Filter

FlashFind installs a `QObject` as an event filter on `QApplication.instance()`. This intercepts **all key events across every window** before they reach any specific widget.

```python
class GlobalHotkeyFilter(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            if matches_hotkey(event):
                show_search_modal()
                return True  # Event consumed
        return super().eventFilter(obj, event)
```

The filter parses the configured hotkey string (e.g. `"Ctrl+O"`) into key + modifier flags and matches against every `KeyPress` event.

## HTTP API (`__init__.py`)

### ThreadingTCPServer

The HTTP server runs in a **daemon thread** so it does not block Anki's main thread or prevent shutdown:

```python
server = ThreadingTCPServer(('127.0.0.1', port), Handler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
```

`ThreadingTCPServer` handles each request in a separate thread, so slow API clients don't block other requests.

### Request Handler

A dynamic `BaseHTTPRequestHandler` subclass is created at runtime, bound to the current `SearchEngine` instance. This avoids global state and makes the handler testable.

### CORS

All responses include `Access-Control-Allow-Origin: *` so browser-based tools (userscripts, extensions) can call the API directly without a proxy.

## Lifecycle Hooks

| Hook | When | Action |
|------|------|--------|
| `gui_hooks.main_window_did_init` | Anki main window created | Initialize add-on, register hotkey, start HTTP server |
| `gui_hooks.collection_did_load` | Collection opened/switched | Build search index |
| `QTimer` (30 min interval) | Periodic | Rebuild index if stale |

## Config Persistence

Settings are stored via Anki's built-in config system:

```python
mw.addonManager.getConfig(__name__)      # Read
mw.addonManager.writeConfig(__name__, config)  # Write
```

The default config lives in `config.json` in the add-on folder. Anki automatically copies this to the user's config on first install.
