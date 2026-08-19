"""
FlashFind for Anki
===================

A fast, fuzzy search modal for Anki cards inspired by Obsidian's Omnisearch.

Features:
- Lightning-fast fuzzy search with typo tolerance (via rapidfuzz)
- Floating search modal with keyboard navigation
- Field-weighted scoring (boost first field)
- Configurable browser behavior
- Automatic index building and periodic refresh
- HTTP API server for external integration
- Global hotkey works across all Anki windows

Install rapidfuzz for best performance:
    pip install rapidfuzz
"""

import os
import sys
import json
import threading
from urllib.parse import urlparse, parse_qs

# Add bundled libraries to path if needed
addon_dir = os.path.dirname(__file__)
libs_dir = os.path.join(addon_dir, 'libs')
if os.path.exists(libs_dir) and libs_dir not in sys.path:
    sys.path.insert(0, libs_dir)

from aqt import mw
from aqt.qt import (
    QAction, QKeySequence, QShortcut, QTimer, QMessageBox,
    QObject, QEvent, QApplication, Qt
)
from aqt import gui_hooks

from .search_index import SearchIndex
from .search_engine import SearchEngine, HAS_RAPIDFUZZ
from .search_modal import SearchModal
from .preferences import show_preferences

# Global state
_search_index = None
_search_engine = None
_search_modal = None
_refresh_timer = None
_http_server = None
_http_server_thread = None


def get_config():
    """Get the addon configuration."""
    return mw.addonManager.getConfig(__name__) or {}


# =============================================================================
# Global Hotkey — works across ALL Anki windows (main, browser, review, etc.)
# =============================================================================

class GlobalHotkeyFilter(QObject):
    """Application-wide event filter that intercepts the search hotkey
    regardless of which window currently has focus."""

    def __init__(self, hotkey_str: str):
        super().__init__()
        self.hotkey_str = hotkey_str
        self.ks = QKeySequence(hotkey_str)
        # Build a simple key+modifier matcher from the sequence
        self._target_key = None
        self._target_mods = None
        self._parse_hotkey()

    def _parse_hotkey(self):
        """Parse the first keybinding in the sequence."""
        # QKeySequence can have multiple bindings; we take the first
        counts = self.ks.count()
        if counts == 0:
            return
        # Extract key and modifiers
        # Unfortunately Qt doesn't expose these directly from QKeySequence,
        # so we use string parsing as a heuristic
        parts = self.hotkey_str.lower().split('+')
        self._target_mods = set()
        key_part = parts[-1].strip()
        for p in parts[:-1]:
            p = p.strip().lower()
            if p in ('ctrl', 'control'):
                self._target_mods.add('ctrl')
            elif p in ('cmd', 'command', 'meta'):
                self._target_mods.add('meta')
            elif p in ('alt', 'option'):
                self._target_mods.add('alt')
            elif p in ('shift'):
                self._target_mods.add('shift')

        # Map key string to Qt.Key
        self._target_key = self._string_to_key(key_part)

    def _string_to_key(self, s: str):
        """Convert a key string to Qt.Key enum."""
        s = s.lower()
        # Letters: Qt.Key.Key_A, Qt.Key.Key_B, etc.
        if len(s) == 1 and 'a' <= s <= 'z':
            return getattr(Qt.Key, 'Key_' + s.upper(), None)
        # Digits: Qt.Key.Key_0, Qt.Key.Key_1, etc.
        if len(s) == 1 and '0' <= s <= '9':
            return getattr(Qt.Key, 'Key_' + s, None)
        # Common named keys
        mapping = {
            'o': Qt.Key.Key_O,
            'p': Qt.Key.Key_P,
            'f': Qt.Key.Key_F,
            'k': Qt.Key.Key_K,
            'space': Qt.Key.Key_Space,
            'return': Qt.Key.Key_Return,
            'enter': Qt.Key.Key_Return,
            'esc': Qt.Key.Key_Escape,
            'tab': Qt.Key.Key_Tab,
        }
        return mapping.get(s)

    def eventFilter(self, obj, event):
        try:
            if event.type() == QEvent.Type.KeyPress:
                key = event.key()
                mods = event.modifiers()

                # Check modifier flags
                has_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
                has_meta = bool(mods & Qt.KeyboardModifier.MetaModifier)
                has_alt = bool(mods & Qt.KeyboardModifier.AltModifier)
                has_shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)

                # Match against target
                if self._target_key and key == self._target_key:
                    mod_match = True
                    if 'ctrl' in self._target_mods and not has_ctrl:
                        mod_match = False
                    if 'meta' in self._target_mods and not has_meta:
                        mod_match = False
                    if 'alt' in self._target_mods and not has_alt:
                        mod_match = False
                    if 'shift' in self._target_mods and not has_shift:
                        mod_match = False
                    # Also ensure no extra modifiers
                    expected_count = len(self._target_mods)
                    actual_count = sum([has_ctrl, has_meta, has_alt, has_shift])
                    if mod_match and expected_count == actual_count:
                        print(f"FlashFind: Hotkey '{self.hotkey_str}' triggered")
                        show_search_modal()
                        return True
        except Exception as e:
            print(f"FlashFind: Error in hotkey event filter: {e}")
            import traceback
            traceback.print_exc()

        return super().eventFilter(obj, event)


# =============================================================================
# HTTP API Server
# =============================================================================

class FlashFindHTTPRequestHandler:
    """Simple HTTP handler for the FlashFind search API."""

    def __init__(self, search_engine):
        self.search_engine = search_engine

    def handle(self, request_path: str) -> tuple:
        """Handle an HTTP request. Returns (status_code, body_dict)."""
        parsed = urlparse(request_path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == '/search' or path == '/search/':
            query = params.get('q', [''])[0]
            if not query:
                return 400, {'error': 'Missing query parameter: ?q=your+search'}

            if not self.search_engine:
                return 503, {'error': 'Search engine not initialized'}

            results = self.search_engine.search(query)
            output = []
            for r in results:
                item = r['item']
                display = self.search_engine.format_result_display(r)
                output.append({
                    'nid': item['nid'],
                    'title': display['title'],
                    'subtitle': display['subtitle'],
                    'deck': item.get('deck', ''),
                    'tags': item.get('tags', []),
                    'score': r['score'],
                    'matched_field': r.get('matched_field', ''),
                })
            return 200, {'query': query, 'results': output, 'count': len(output)}

        elif path == '/health' or path == '/health/':
            return 200, {'status': 'ok', 'indexed_notes': self.search_engine.search_index.size() if self.search_engine else 0}

        else:
            return 404, {'error': 'Not found', 'endpoints': ['/search?q=...', '/health']}


def _make_http_handler_class(handler_instance):
    """Dynamically create a BaseHTTPRequestHandler subclass."""
    from http.server import BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # Suppress default logging; we log selectively
            pass

        def do_GET(self):
            status, body = handler_instance.handle(self.path)
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(body).encode('utf-8'))

    return Handler


def start_http_server(search_engine, port: int = 51361):
    """Start the HTTP API server in a background thread."""
    global _http_server, _http_server_thread

    if _http_server:
        try:
            _http_server.shutdown()
        except Exception:
            pass
        _http_server = None

    from socketserver import ThreadingTCPServer

    handler_instance = FlashFindHTTPRequestHandler(search_engine)
    HandlerClass = _make_http_handler_class(handler_instance)

    try:
        _http_server = ThreadingTCPServer(('127.0.0.1', port), HandlerClass)
    except OSError as e:
        print(f"FlashFind: Could not start HTTP server on port {port}: {e}")
        return

    _http_server_thread = threading.Thread(target=_http_server.serve_forever, daemon=True)
    _http_server_thread.start()
    print(f"FlashFind: HTTP API server listening on http://127.0.0.1:{port}/")
    print(f"FlashFind:   Search: http://127.0.0.1:{port}/search?q=your+query")
    print(f"FlashFind:   Health: http://127.0.0.1:{port}/health")


def stop_http_server():
    """Stop the HTTP API server."""
    global _http_server, _http_server_thread
    if _http_server:
        try:
            _http_server.shutdown()
            print("FlashFind: HTTP API server stopped")
        except Exception:
            pass
        _http_server = None
        _http_server_thread = None


# =============================================================================
# Addon Lifecycle
# =============================================================================

def init_addon():
    """Initialize the FlashFind addon."""
    global _search_index, _search_engine, _refresh_timer

    config = get_config()

    # Initialize search components
    _search_index = SearchIndex(config)
    _search_engine = SearchEngine(_search_index, config)

    # Build index when collection loads
    gui_hooks.collection_did_load.append(on_collection_loaded)

    # If collection is already loaded, build now
    if mw.col:
        on_collection_loaded(mw.col)

    # Setup periodic refresh
    interval_ms = config.get('index_refresh_interval_minutes', 30) * 60 * 1000
    _refresh_timer = QTimer(mw)
    _refresh_timer.timeout.connect(on_refresh_timer)
    _refresh_timer.start(interval_ms)

    # Add menu items
    _add_menu_items()

    # Register GLOBAL hotkey via application event filter
    _register_global_hotkey(config)

    # Start HTTP API server if enabled
    if config.get('http_server_enabled', True):
        start_http_server(_search_engine, config.get('http_server_port', 51361))

    # Warn if rapidfuzz is missing
    if not HAS_RAPIDFUZZ:
        _show_rapidfuzz_warning()


def on_collection_loaded(col):
    """Called when an Anki collection is loaded."""
    global _search_index
    if _search_index:
        print("FlashFind: Building search index...")
        _search_index.build()


def on_refresh_timer():
    """Periodic refresh of the search index."""
    global _search_index
    if _search_index and _search_index.is_stale():
        # Only refresh if modal is not open
        if _search_modal is None or not _search_modal.isVisible():
            print("FlashFind: Refreshing search index...")
            _search_index.build()


def _add_menu_items():
    """Add menu items to Anki's Tools menu."""
    search_action = QAction("FlashFind", mw)
    search_action.setShortcut(QKeySequence("Ctrl+O"))
    search_action.triggered.connect(show_search_modal)
    mw.form.menuTools.addAction(search_action)

    prefs_action = QAction("FlashFind Preferences...", mw)
    prefs_action.triggered.connect(lambda: show_preferences(mw, __name__))
    mw.form.menuTools.addAction(prefs_action)

    rebuild_action = QAction("FlashFind: Rebuild Index", mw)
    rebuild_action.triggered.connect(_rebuild_index)
    mw.form.menuTools.addAction(rebuild_action)

    debug_action = QAction("FlashFind: Debug Note by ID...", mw)
    debug_action.triggered.connect(_debug_note_dialog)
    mw.form.menuTools.addAction(debug_action)


def _register_global_hotkey(config):
    """Register a truly global hotkey via QApplication event filter.

    Works in ALL Anki windows: main window, Card Browser, Reviewer, etc.
    """
    hotkey = config.get('hotkey', 'Ctrl+O')
    try:
        app = QApplication.instance()
        if app:
            # Remove any existing filter first
            existing = getattr(app, '_flashfind_hotkey_filter', None)
            if existing:
                app.removeEventFilter(existing)

            filt = GlobalHotkeyFilter(hotkey)
            app.installEventFilter(filt)
            app._flashfind_hotkey_filter = filt
            print(f"FlashFind: Global hotkey '{hotkey}' registered (works in all windows)")
    except Exception as e:
        print(f"FlashFind: Failed to register global hotkey '{hotkey}': {e}")


def show_search_modal():
    """Show or focus the search modal."""
    global _search_modal, _search_index, _search_engine

    # Refresh index if stale before showing
    if _search_index and _search_index.is_stale():
        _search_index.build()

    # Update config in case it changed
    config = get_config()
    if _search_engine:
        _search_engine.config = config

    if _search_modal is not None and _search_modal.isVisible():
        _search_modal.raise_()
        _search_modal.activateWindow()
        _search_modal.search_input.setFocus()
        _search_modal.search_input.selectAll()
        return

    if _search_engine is None:
        QMessageBox.warning(
            mw, "FlashFind",
            "Search engine not initialized. Please wait for indexing to complete."
        )
        return

    _search_modal = SearchModal(_search_engine, config, mw)
    _search_modal.show()


def _rebuild_index():
    """Manually trigger an index rebuild."""
    global _search_index
    if _search_index:
        QMessageBox.information(mw, "FlashFind", "Rebuilding search index...")
        _search_index.build()


def _debug_note_dialog():
    """Prompt for a note ID and dump its index/search diagnostics."""
    from aqt.qt import QInputDialog

    nid_str, ok = QInputDialog.getText(
        mw, "Debug Note", "Enter note ID (nid):"
    )
    if not ok or not nid_str.strip():
        return

    try:
        nid = int(nid_str.strip())
    except ValueError:
        QMessageBox.warning(mw, "Debug Note", "Invalid note ID. Must be a number.")
        return

    item = _search_index.get_item(nid) if _search_index else None
    if not item:
        QMessageBox.warning(
            mw, "Debug Note",
            f"Note {nid} not found in index.\n\n"
            f"Index size: {_search_index.size() if _search_index else 'N/A'}\n"
            f"Try rebuilding the index first."
        )
        return

    report = f"Note ID: {nid}\n"
    report += f"Deck: {item.get('deck', 'N/A')}\n"
    report += f"Note type: {item.get('notetype', 'N/A')}\n"
    report += f"Tags: {', '.join(item.get('tags', []))}\n\n"
    report += "Fields (after HTML + cloze stripping):\n"
    for name, text in item['fields'].items():
        preview = text[:200].replace('\n', '\\n')
        if len(text) > 200:
            preview += "..."
        report += f"  [{name}] ({len(text)} chars): {preview}\n\n"

    if _search_engine:
        report += "--- Search Diagnostics ---\n"
        query = "field of the possible field of the probable"
        report += f"Query: '{query}'\n\n"

        query_lower = query.lower()
        query_words = [w for w in query_lower.split() if len(w) >= 3]
        all_text = " ".join(item['fields'].values()).lower()

        for fname, ftext in item['fields'].items():
            text_lower = ftext.lower()
            exact = text_lower == query_lower
            prefix = text_lower.startswith(query_lower)
            substr = query_lower in text_lower
            report += (
                f"  Field '{fname}':\n"
                f"    exact_match={exact}, prefix={prefix}, substring={substr}\n"
                f"    field_len={len(ftext)}, query_len={len(query)}\n"
            )
            if substr:
                idx = text_lower.find(query_lower)
                snippet = ftext[max(0, idx-20):idx+len(query)+20]
                report += f"    match_at={idx}, snippet='{snippet}'\n"
            report += "\n"

        report += f"All-text word check: query_words={query_words}\n"
        missing = [w for w in query_words if w not in all_text]
        report += f"  missing_words={missing}\n"
        report += f"  all_words_present={len(missing) == 0}\n"

    QMessageBox.information(mw, f"Debug Note {nid}", report)


def _show_rapidfuzz_warning():
    """Show a one-time warning about missing rapidfuzz."""
    config = get_config()
    if not config.get('rapidfuzz_warning_shown', False):
        QMessageBox.information(
            mw,
            "FlashFind",
            "<b>RapidFuzz Not Installed</b><br><br>"
            "FlashFind works best with the rapidfuzz library installed.<br><br>"
            "Without it, search will use a slower fallback.<br><br>"
            "To install rapidfuzz, run:<br>"
            "<code>pip install rapidfuzz</code><br><br>"
            "in your Python environment."
        )

        config['rapidfuzz_warning_shown'] = True
        mw.addonManager.writeConfig(__name__, config)


# Initialize when Anki loads
gui_hooks.main_window_did_init.append(init_addon)
