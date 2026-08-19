"""Fuzzy search engine for FlashFind for Anki.

Three-phase search with strict tiering:
  Tier 1: Phrase/substring matches (always outrank lower tiers)
  Tier 2: Multi-word proximity matches  
  Tier 3: Fuzzy typo-tolerance fallback
"""

from typing import Dict, List, Any, Optional, Tuple

from .utils import make_excerpt

# Try to import rapidfuzz
try:
    from rapidfuzz import fuzz, process
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False
    print("FlashFind: rapidfuzz not installed. Falling back to simple substring search.")

# Phase bonuses ensure tier ordering: a weak Tier-1 match still outranks any Tier-2 match
PHRASE_BONUS = 1000
PROXIMITY_BONUS = 500
FUZZY_BONUS = 0


class SearchEngine:
    """Search engine that supports fuzzy matching with field weighting."""

    SCORERS = {
        'ratio': fuzz.ratio if HAS_RAPIDFUZZ else None,
        'partial_ratio': fuzz.partial_ratio if HAS_RAPIDFUZZ else None,
        'token_sort_ratio': fuzz.token_sort_ratio if HAS_RAPIDFUZZ else None,
        'token_set_ratio': fuzz.token_set_ratio if HAS_RAPIDFUZZ else None,
        'WRatio': fuzz.WRatio if HAS_RAPIDFUZZ else None,
    }

    def __init__(self, search_index, config: Dict[str, Any]):
        self.search_index = search_index
        self.config = config

    def search(self, query: str) -> List[Dict[str, Any]]:
        """Search the index and return ranked results.

        Supports quoted exact phrases: "field of the possible" searches for that
        exact phrase (after HTML/cloze stripping). Mixed quoted/unquoted is allowed.
        """
        if not query or not self.search_index.index:
            return []

        query = query.strip()
        if not query:
            return []

        limit = self.config.get('results_limit', 50)

        # Parse quoted phrases and remaining words
        quoted_phrases, remaining_words = self._parse_query(query)
        print(f"FlashFind: Query='{query}'  quoted={quoted_phrases}  words={remaining_words}")

        # Build the search text for each phase (without quotes)
        search_text = ' '.join(quoted_phrases + remaining_words).lower()
        search_words = [w for w in search_text.split() if len(w) >= 2]

        # Phase 1: Phrase/substring matches
        phrase_results = self._phrase_search(search_text, quoted_phrases)
        print(f"FlashFind: Tier-1 phrase matches: {len(phrase_results)}")

        # Phase 2: Multi-word proximity
        prox_results = self._proximity_search(search_text, search_words, exclude_nids=set(phrase_results.keys()))
        print(f"FlashFind: Tier-2 proximity matches: {len(prox_results)}")

        # Phase 3: Fuzzy fallback
        excluded = set(phrase_results.keys()) | set(prox_results.keys())
        fuzzy_results = self._fuzzy_search(search_text, exclude_nids=excluded)
        print(f"FlashFind: Tier-3 fuzzy matches: {len(fuzzy_results)}")

        tier1 = sorted(phrase_results.values(), key=lambda x: x['raw_score'], reverse=True)
        tier2 = sorted(prox_results.values(), key=lambda x: x['raw_score'], reverse=True)
        tier3 = sorted(fuzzy_results, key=lambda x: x['raw_score'], reverse=True)

        combined = tier1 + tier2 + tier3

        for i, r in enumerate(combined[:5]):
            print(f"FlashFind:  #{i+1} nid={r['item']['nid']} "
                  f"tier={r['tier']} raw={r['raw_score']:.1f} final={r['score']:.1f} "
                  f"field={r.get('matched_field','?')} deck={r['item'].get('deck','?')}")

        return combined[:limit]

    def _parse_query(self, query: str) -> Tuple[List[str], List[str]]:
        """Extract quoted phrases and remaining unquoted words.

        Returns:
            quoted_phrases: List of exact phrases inside "..." (quotes stripped)
            remaining_words: List of unquoted words
        """
        import re
        quoted = []
        remaining = []

        # Simple state machine to parse quotes
        i = 0
        while i < len(query):
            if query[i] == '"':
                # Find closing quote
                j = query.find('"', i + 1)
                if j == -1:
                    # Unclosed quote — treat rest as quoted
                    phrase = query[i + 1:].strip()
                    if phrase:
                        quoted.append(phrase)
                    break
                else:
                    phrase = query[i + 1:j].strip()
                    if phrase:
                        quoted.append(phrase)
                    i = j + 1
            else:
                # Collect unquoted text
                j = i
                while j < len(query) and query[j] != '"':
                    j += 1
                text = query[i:j].strip()
                if text:
                    remaining.extend(text.split())
                i = j

        return quoted, remaining

    def _phrase_search(self, query_lower: str, quoted_phrases: List[str]) -> Dict[int, Dict[str, Any]]:
        """Tier 1: Find notes where the query (or a significant prefix) appears as a substring.

        If quoted_phrases are present, exact-phrase matches get a massive boost.
        """
        query_len = len(query_lower)
        results: Dict[int, Dict[str, Any]] = {}

        first_field = self.search_index.first_field_name
        first_weight = self.config.get('first_field_weight', 2.0)
        other_weight = self.config.get('other_field_weight', 1.0)
        boost_first = self.config.get('boost_first_field', True)

        # Normalize quoted phrases to lowercase
        quoted_lower = [p.lower() for p in quoted_phrases]

        # Build progressively shorter query prefixes to catch partial phrase matches
        query_words = query_lower.split()
        prefixes = []
        for n in range(len(query_words), 0, -1):
            prefix = ' '.join(query_words[:n])
            weight = 1.0 - ((len(query_words) - n) * 0.05)
            prefixes.append((prefix, max(0.6, weight)))

        for item in self.search_index.index:
            nid = item['nid']
            best_raw = 0.0
            best_field = None
            best_text = ""
            best_match = ""

            for field_name, field_text in item['fields'].items():
                if not field_text:
                    continue

                text_lower = field_text.lower()
                field_best = 0.0
                matched_prefix = ""

                # Check quoted phrases first (highest priority)
                for phrase in quoted_lower:
                    phrase_len = len(phrase)
                    if phrase in text_lower:
                        # Exact quoted phrase match = massive score
                        density = phrase_len / len(field_text)
                        raw = (250.0 + density * 50.0)
                        if raw > field_best:
                            field_best = raw
                            matched_prefix = phrase

                # Then check regular prefixes
                for prefix, prefix_weight in prefixes:
                    prefix_len = len(prefix)

                    if text_lower == prefix:
                        raw = 200.0 * prefix_weight
                    elif text_lower.startswith(prefix):
                        density = prefix_len / len(field_text)
                        raw = (180.0 + density * 20.0) * prefix_weight
                    elif prefix in text_lower:
                        density = prefix_len / len(field_text)
                        raw = (150.0 + density * 30.0) * prefix_weight
                    else:
                        continue

                    if raw > field_best:
                        field_best = raw
                        matched_prefix = prefix

                if field_best > best_raw:
                    best_raw = field_best
                    best_field = field_name
                    best_text = field_text
                    best_match = matched_prefix

            if best_raw > 0:
                is_first = (best_field == first_field)
                weight = first_weight if (boost_first and is_first) else other_weight
                final_score = (best_raw * weight) + PHRASE_BONUS

                excerpt = make_excerpt(best_text, best_match, self.config.get('excerpt_length', 80))
                results[nid] = {
                    'score': final_score,
                    'raw_score': best_raw,
                    'tier': 1,
                    'item': item,
                    'excerpt': excerpt,
                    'matched_field': best_field,
                }

        return results

    def _proximity_search(self, query_lower: str, query_words: List[str], exclude_nids: set) -> Dict[int, Dict[str, Any]]:
        """Tier 2: Notes where multiple query words appear close together in the same field.

        Requires at least 2 query words matched in a single field.
        Single-word matches are rejected (they belong in fuzzy tier if at all).
        """
        if len(query_words) < 2:
            return {}

        # Deduplicate
        seen = set()
        unique_words = []
        for w in query_words:
            if w not in seen:
                seen.add(w)
                unique_words.append(w)
        query_words = unique_words
        total = len(query_words)

        results: Dict[int, Dict[str, Any]] = {}

        first_field = self.search_index.first_field_name
        first_weight = self.config.get('first_field_weight', 2.0)
        other_weight = self.config.get('other_field_weight', 1.0)
        boost_first = self.config.get('boost_first_field', True)

        for item in self.search_index.index:
            nid = item['nid']
            if nid in exclude_nids:
                continue

            best_raw = 0.0
            best_field = None
            best_text = ""

            for field_name, field_text in item['fields'].items():
                if not field_text:
                    continue

                text_lower = field_text.lower()
                words_in_field = text_lower.split()

                # Find positions of each query word
                positions: Dict[str, List[int]] = {}
                for qw in query_words:
                    pos_list = []
                    for wi, w in enumerate(words_in_field):
                        if w.startswith(qw) or qw in w:
                            pos_list.append(wi)
                    if pos_list:
                        positions[qw] = pos_list

                matched_count = len(positions)
                if matched_count < 2:
                    continue  # Need at least 2 words in same field

                # Find best proximity window
                all_pos = []
                for qw, pos_list in positions.items():
                    for p in pos_list:
                        all_pos.append((p, qw))
                all_pos.sort()

                best_window = 0.0
                for i in range(len(all_pos)):
                    window_words = set()
                    for j in range(i, min(i + matched_count * 3, len(all_pos))):
                        window_words.add(all_pos[j][1])
                        window_size = all_pos[j][0] - all_pos[i][0] + 1
                        if window_size <= 0:
                            window_size = 1

                        coverage = len(window_words) / total
                        proximity = max(0, 40.0 - window_size)
                        window_score = 20.0 + (coverage * 50.0) + proximity

                        if window_score > best_window:
                            best_window = window_score

                is_first = (field_name == first_field)
                weight = first_weight if (boost_first and is_first) else other_weight
                raw = best_window * weight

                if raw > best_raw:
                    best_raw = raw
                    best_field = field_name
                    best_text = field_text

            if best_raw > 0:
                final_score = best_raw + PROXIMITY_BONUS
                excerpt = make_excerpt(best_text, query_lower, self.config.get('excerpt_length', 80))
                results[nid] = {
                    'score': final_score,
                    'raw_score': best_raw,
                    'tier': 2,
                    'item': item,
                    'excerpt': excerpt,
                    'matched_field': best_field,
                }

        return results

    def _fuzzy_search(self, query: str, exclude_nids: set) -> List[Dict[str, Any]]:
        """Tier 3: Fuzzy search for typo tolerance. Strict cutoff to avoid noise."""
        if not HAS_RAPIDFUZZ:
            return []

        scorer = self._get_scorer()
        limit = self.config.get('results_limit', 50)

        first_field = self.search_index.first_field_name
        first_weight = self.config.get('first_field_weight', 2.0)
        other_weight = self.config.get('other_field_weight', 1.0)
        boost_first = self.config.get('boost_first_field', True)

        entries: List[Tuple[int, str, str]] = []
        for item in self.search_index.index:
            if item['nid'] in exclude_nids:
                continue
            for field_name, text in item['fields'].items():
                if text:
                    entries.append((item['nid'], field_name, text))

        if not entries:
            return []

        texts = [text for _, _, text in entries]

        matches = process.extract(
            query,
            texts,
            scorer=scorer,
            limit=min(limit * 3, len(texts)),
            score_cutoff=45,
        )

        note_scores: Dict[int, Dict[str, Any]] = {}
        for match_text, score, idx in matches:
            nid, field_name, _ = entries[idx]

            is_first = (field_name == first_field)
            weight = first_weight if (boost_first and is_first) else other_weight
            raw = score * weight

            # Reject very short text matches against long queries
            if len(match_text) < len(query) * 0.2 and raw < 60:
                continue

            if nid not in note_scores or note_scores[nid]['score'] < raw + FUZZY_BONUS:
                item = self.search_index.get_item(nid)
                if item:
                    excerpt = make_excerpt(match_text, query, self.config.get('excerpt_length', 80))
                    note_scores[nid] = {
                        'score': raw + FUZZY_BONUS,
                        'raw_score': raw,
                        'tier': 3,
                        'item': item,
                        'excerpt': excerpt,
                        'matched_field': field_name,
                    }

        return sorted(note_scores.values(), key=lambda x: x['raw_score'], reverse=True)

    def _get_scorer(self):
        """Get the configured fuzzy scorer."""
        mode = self.config.get('search_mode', 'token_set_ratio')
        return self.SCORERS.get(mode, fuzz.token_set_ratio if HAS_RAPIDFUZZ else None)

    def format_result_display(self, result: Dict[str, Any]) -> Dict[str, str]:
        """Format a search result for display in the UI."""
        item = result['item']
        field_names = item['field_names']

        matched_field = result.get('matched_field')
        if matched_field and matched_field in item['fields']:
            title = item['fields'][matched_field]
        elif field_names:
            title = item['fields'].get(field_names[0], 'Untitled')
        else:
            title = 'Untitled'

        if len(title) > 80:
            title = title[:80].rstrip() + "..."

        parts = []
        if self.config.get('show_deck_name', True) and item.get('deck'):
            parts.append(f"Deck: {item['deck']}")
        if self.config.get('show_tags', False) and item.get('tags'):
            tags_str = ', '.join(item['tags'][:3])
            if len(item['tags']) > 3:
                tags_str += "..."
            parts.append(f"Tags: {tags_str}")
        if result.get('excerpt'):
            parts.append(result['excerpt'])

        subtitle = '  |  '.join(parts) if parts else ''

        return {
            'title': title,
            'subtitle': subtitle,
            'nid': str(item['nid']),
            'score': int(result['score'])
        }
