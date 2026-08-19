# FlashFind for Anki

> Lightning-fast fuzzy search for your Anki cards — inspired by Obsidian's Omnisearch.

FlashFind is an Anki add-on that brings instant, typo-tolerant search to your entire card collection. Open a floating search modal from anywhere in Anki with a global hotkey, type a few words, and jump directly to the card you need.

## Features

- **Fuzzy Search** — Typo-tolerant matching across all card fields using RapidFuzz
- **Floating Modal** — Dark-themed, keyboard-driven search that works everywhere
- **Quoted Exact Phrases** — `"field of the possible"` finds that exact phrase
- **Cloze-aware Indexing** — Anki cloze syntax (`{{c1::word}}`) is stripped before searching
- **Field Weighting** — Boost the first field (usually "Front") for better relevance
- **Global Hotkey** — `Ctrl+O` works in *every* Anki window: main, browser, reviewer
- **HTTP API** — Query your collection from external tools via localhost REST API
- **Smart Ranking** — Exact phrase matches always outrank scattered word matches
- **Auto-Refreshing Index** — Index rebuilds on startup and refreshes periodically

## Quick Start

### Install

1. Download `flashfind-1.0.0.ankiaddon` from [Releases](../../releases)
2. Double-click the file (Anki opens and prompts to install)
3. Restart Anki

### Search

| Action | Key |
|--------|-----|
| Open search | `Ctrl+O` (works everywhere in Anki) |
| Navigate results | `↑` / `↓` |
| Open in browser (default) | `Enter` |
| Open in browser (alt) | `Ctrl+Enter` |
| Close modal | `Esc` |

### Search Syntax

| Query | Behavior |
|-------|----------|
| `field of the possible` | Finds cards containing all words (any order, any field) |
| `"field of the possible"` | **Exact phrase** — words must appear consecutively |
| `"field of the" possible probable` | Exact phrase + extra required words |

## Preferences

Open **Tools → FlashFind Preferences...** to customize:

| Setting | Description | Default |
|---------|-------------|---------|
| Global hotkey | Key combo to open search | `Ctrl+O` |
| Max results | Results shown in modal | 50 |
| Boost first field | Weight first field higher | On |
| First field weight | Multiplier for first field | 2.0× |
| Default browser action | `Enter` behavior | New window |
| HTTP server | Enable REST API | On |
| HTTP port | API port | 52468 |

## HTTP API

FlashFind exposes a localhost REST API for external integration. The server listens on `127.0.0.1` only — it is **not accessible from other machines**.

### `GET /search?q=<query>`

Search your collection and return ranked results.

```bash
curl "http://127.0.0.1:52468/search?q=field+of+the+possible"
```

**Response:**
```json
{
  "query": "field of the possible",
  "count": 3,
  "results": [
    {
      "nid": 1781805823917,
      "title": "Integrating AI into the already entrenched structures...",
      "subtitle": "Deck: Evergreen  |  ...the field of the possible to the field...",
      "deck": "Evergreen",
      "tags": [],
      "score": 1071,
      "matched_field": "Text"
    }
  ]
}
```

**Fields:**
- `nid` — Note ID (use `nid:XXXX` in Anki's browser to open)
- `title` — Matched field content (truncated)
- `subtitle` — Deck, tags, and contextual excerpt
- `score` — Internal ranking score (higher = better match)
- `matched_field` — Which field matched the query

### `GET /health`

Check server status.

```bash
curl "http://127.0.0.1:52468/health"
```

**Response:**
```json
{
  "status": "ok",
  "indexed_notes": 12000
}
```

## How Search Works

FlashFind uses a **three-tier** search algorithm. Every query runs through all three phases, but results are strictly ordered by tier — a Tier 1 result always outranks any Tier 2 result.

### Tier 1 — Phrase/Substring Matches

Scans every note for exact, prefix, and substring matches.

| Match type | Score range |
|-----------|-------------|
| Exact field == query | ~200 |
| Field starts with query | ~180–200 |
| Query appears inside field | ~150–180 |

If you use **quoted phrases** (`"field of the possible"`), exact-phrase matches get a massive bonus and rise to the top.

### Tier 2 — Multi-Word Proximity

Finds notes where **at least half** of the query's significant words (≥2 characters) appear **close together in the same field**.

Uses a sliding window to reward tight word clusters. A note with `"field of the possible"` scores much higher than a note with just `"possible"` scattered among unrelated text.

**Single-word matches are rejected** — they don't belong here.

### Tier 3 — Fuzzy Fallback

Uses RapidFuzz `token_set_ratio` for typo tolerance and word-reordering. Strict score cutoff (≥45) prevents noise.

Only runs on notes not already found in Tiers 1–2.

## Indexing

On startup, FlashFind reads **all notes** from your collection and builds an in-memory index. This takes well under a second for typical collections (10–20k notes).

The index is refreshed every 30 minutes while Anki is open. You can force a rebuild via **Tools → FlashFind: Rebuild Index**.

### Text Processing

Before indexing, each field is cleaned:
1. **HTML stripped** — `<br>`, `<div>`, `<b>`, etc. removed
2. **Cloze syntax stripped** — `{{c1::possible}}` → `possible`
3. **Whitespace normalized**

This means searching for `"possible"` finds cards containing `{{c1::possible}}`.

## Project Structure

```
anki-flashfind/
├── __init__.py          # Entry point, hooks, HTTP server, global hotkey
├── search_index.py      # Index building (main-thread, collection-safe)
├── search_engine.py     # Three-tier search algorithm
├── search_modal.py      # Floating search UI (dark theme)
├── preferences.py       # Settings dialog
├── utils.py             # HTML/cloze stripping, text helpers
├── build.py             # Package builder for .ankiaddon
├── config.json          # Default settings
├── manifest.json        # AnkiWeb metadata
├── libs/                # Bundled rapidfuzz (macOS ARM64)
├── README.md            # This file
└── docs/                # Detailed documentation
    ├── API.md           # HTTP API reference
    ├── ARCHITECTURE.md  # Internal design
    └── DEVELOPMENT.md   # Build & contribution guide
```

## License

MIT License

## Credits

- Inspired by [Omnisearch](https://github.com/scambier/obsidian-omnisearch) for Obsidian by Simon Cambier
- Fuzzy matching powered by [RapidFuzz](https://github.com/maxbachmann/RapidFuzz)
