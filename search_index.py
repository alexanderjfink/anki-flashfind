"""Search index building and management for FlashFind for Anki."""

import time
from typing import Dict, List, Optional, Any, Set

from aqt import mw

from .utils import clean_field


def build_index_sync() -> List[Dict[str, Any]]:
    """Build the search index synchronously on the main thread.

    Anki's collection is NOT thread-safe. We must access it from the main thread.
    For a typical collection of 10-20k notes, this takes < 1 second.
    """
    col = mw.col
    if not col:
        print("FlashFind: No collection loaded, cannot build index")
        return []

    try:
        # find_notes("") returns ALL notes in the collection
        note_ids = col.find_notes("")
        total = len(note_ids)
        print(f"FlashFind: Found {total} note IDs in collection")

        index = []
        deck_counts: Dict[str, int] = {}
        notetype_counts: Dict[str, int] = {}

        for i, nid in enumerate(note_ids):
            try:
                note = col.get_note(nid)
                notetype = note.note_type()

                if not notetype:
                    continue

                field_names = list(col.models.field_names(notetype))
                fields = {}

                for name in field_names:
                    value = note[name] if name in note else ""
                    fields[name] = clean_field(value)

                # Get deck from first card
                cards = note.cards()
                deck_name = ""
                if cards:
                    try:
                        deck_name = col.decks.name(cards[0].did)
                    except Exception:
                        deck_name = ""

                # Track diagnostics
                deck_counts[deck_name] = deck_counts.get(deck_name, 0) + 1
                nt_name = notetype.get('name', 'Unknown')
                notetype_counts[nt_name] = notetype_counts.get(nt_name, 0) + 1

                index.append({
                    'nid': nid,
                    'fields': fields,
                    'field_names': field_names,
                    'deck': deck_name,
                    'tags': list(note.tags),
                    'notetype': nt_name
                })

            except Exception as e:
                print(f"FlashFind: Error indexing note {nid}: {e}")
                continue

        # Diagnostic output
        print(f"FlashFind: Successfully indexed {len(index)} notes")
        print(f"FlashFind: Decks found: {dict(sorted(deck_counts.items(), key=lambda x: -x[1])[:10])}")
        print(f"FlashFind: Note types found: {dict(sorted(notetype_counts.items(), key=lambda x: -x[1])[:10])}")

        return index

    except Exception as e:
        print(f"FlashFind: Error building index: {e}")
        import traceback
        traceback.print_exc()
        return []


class SearchIndex:
    """Manages the in-memory search index."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.index: List[Dict[str, Any]] = []
        self.index_by_nid: Dict[int, Dict[str, Any]] = {}
        self.field_lists: Dict[str, List[tuple]] = {}
        self.first_field_name: Optional[str] = None
        self.is_building: bool = False
        self.last_build_time: float = 0

    def build(self):
        """Build the index synchronously on the main thread."""
        if self.is_building:
            return

        self.is_building = True
        try:
            index = build_index_sync()
            self._set_index(index)
        finally:
            self.is_building = False

    def _set_index(self, index: List[Dict[str, Any]]):
        """Update the internal index structures."""
        self.index = index
        self.index_by_nid = {item['nid']: item for item in index}
        self.last_build_time = time.time()

        # Collect ALL unique field names across ALL note types
        all_field_names: Set[str] = set()
        for item in index:
            all_field_names.update(item['field_names'])

        # Determine first field name (most common first field across all note types)
        if index:
            first_fields = [item['field_names'][0] for item in index if item['field_names']]
            if first_fields:
                from collections import Counter
                self.first_field_name = Counter(first_fields).most_common(1)[0][0]
            else:
                self.first_field_name = None
        else:
            self.first_field_name = None

        # Build per-field lists for rapid searching
        self.field_lists = {}
        for field_name in sorted(all_field_names):
            self.field_lists[field_name] = [
                (item['nid'], item['fields'].get(field_name, ''))
                for item in index
            ]

        print(f"FlashFind: Index ready — {len(index)} notes, {len(all_field_names)} unique fields")
        if self.first_field_name:
            print(f"FlashFind: First field (most common): {self.first_field_name}")

    def is_stale(self) -> bool:
        """Check if the index needs to be refreshed."""
        if not self.last_build_time:
            return True

        elapsed_minutes = (time.time() - self.last_build_time) / 60
        return elapsed_minutes > self.config.get('index_refresh_interval_minutes', 30)

    def get_item(self, nid: int) -> Optional[Dict[str, Any]]:
        """Get an indexed item by note ID."""
        return self.index_by_nid.get(nid)

    def size(self) -> int:
        """Return the number of indexed notes."""
        return len(self.index)
