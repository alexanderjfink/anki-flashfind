# Development Guide

This document explains how to set up a development environment, build the add-on, and contribute changes.

## Project Structure

```
anki-flashfind/
├── __init__.py          # Entry point, hooks, HTTP server, global hotkey
├── search_index.py      # Index building (main-thread, collection-safe)
├── search_engine.py     # Three-tier search algorithm
├── search_modal.py      # Floating search UI
├── preferences.py       # Settings dialog
├── utils.py             # HTML/cloze stripping, text helpers
├── build.py             # Package builder for .ankiaddon
├── config.json          # Default configuration
├── manifest.json        # AnkiWeb metadata
├── libs/                # Bundled rapidfuzz
├── README.md            # User-facing documentation
└── docs/                # Detailed documentation
    ├── API.md
    ├── ARCHITECTURE.md
    └── DEVELOPMENT.md
```

## Setting Up

### 1. Clone or copy the repository

```bash
cd ~/workspace
git clone <repo-url> anki-flashfind
cd anki-flashfind
```

### 2. Install in Anki for development

Symlink the project folder into Anki's add-ons directory:

**macOS:**
```bash
ln -s $(pwd) ~/Library/Application\ Support/Anki2/addons21/flashfind_dev
```

**Windows:**
```cmd
mklink /D "%APPDATA%\Anki2\addons21\flashfind_dev" "C:\path\to\anki-flashfind"
```

**Linux:**
```bash
ln -s $(pwd) ~/.local/share/Anki2/addons21/flashfind_dev
```

Restart Anki. The add-on loads from your working directory, so changes take effect immediately (no rebuild needed for Python changes).

### 3. Install RapidFuzz (optional but recommended)

```bash
# If using the system Python
pip install rapidfuzz

# If using Anki's bundled Python (macOS)
/Applications/Anki.app/Contents/MacOS/pip install rapidfuzz
```

If RapidFuzz is not installed, FlashFind falls back to a simple substring search. For development, installing it gives you the full fuzzy matching behavior.

## Making Changes

### Python Files

Edit any `.py` file and restart Anki to reload. Or use the [Anki add-on reloader](https://ankiweb.net/shared/info/2089200096) for faster iteration.

### Config Defaults

Edit `config.json` to change default settings for new installs. Existing users keep their saved config; changes here only affect fresh installs.

### Adding Dependencies

If you need to bundle a Python package:

1. Download the platform-specific wheel (e.g., from PyPI)
2. Extract it into `libs/`
3. Update `build.py` if new top-level directories need inclusion

Currently bundled: `rapidfuzz` (macOS ARM64, Python 3.13).

## Building the `.ankiaddon` Package

```bash
python3 build.py
```

This creates `flashfind-1.0.0.ankiaddon` in the project root. The file is a standard ZIP archive with a `.ankiaddon` extension.

To change the version, edit `manifest.json`:

```json
{
  "name": "FlashFind",
  "package": "flashfind",
  "version": "1.1.0"
}
```

## Testing

### Manual Testing Checklist

- [ ] Install fresh, verify index builds on startup
- [ ] Press `Ctrl+O` in main window → modal opens
- [ ] Press `Ctrl+O` in Card Browser → modal opens
- [ ] Press `Ctrl+O` in Reviewer → modal opens
- [ ] Search unquoted: `field of the possible` → results appear
- [ ] Search quoted: `"field of the possible"` → exact phrase ranked first
- [ ] Single-word search: `possible` → no single-char vim card spam
- [ ] Navigate with ↑/↓, open with Enter and Ctrl+Enter
- [ ] Open Preferences, change a setting, verify it persists
- [ ] Rebuild index via menu → no crash
- [ ] HTTP API: `curl http://127.0.0.1:51361/health` → returns ok
- [ ] HTTP API: `curl 'http://127.0.0.1:51361/search?q=test'` → returns results

### Viewing Console Output

FlashFind prints diagnostic messages to stdout/stderr:

**macOS:**
```bash
/Applications/Anki.app/Contents/MacOS/Anki
```

**Windows:**
Launch Anki from Command Prompt:
```cmd
"C:\Program Files\Anki\anki.exe"
```

Look for lines starting with `FlashFind:`.

## Debugging a Specific Note

Use the built-in debug tool:

1. In Anki: **Tools → FlashFind: Debug Note by ID...**
2. Enter a note ID (e.g. `1781805823917`)
3. The dialog shows:
   - Indexed field values (after HTML + cloze stripping)
   - Exact/prefix/substring match diagnostics
   - Word-level coverage analysis

## Code Style

- **Line length**: 100 characters max
- **Quotes**: Double quotes for strings, single quotes for dict keys where readable
- **Type hints**: Used for function signatures and complex data structures
- **Docstrings**: Google-style for public functions and classes

## Release Checklist

1. Update version in `manifest.json`
2. Update `CHANGELOG.md` (if present)
3. Run `python3 build.py`
4. Test the `.ankiaddon` file in a clean Anki profile
5. Tag the release in git
6. Upload `flashfind-X.Y.Z.ankiaddon` to GitHub Releases

## Troubleshooting Development Issues

### Changes not appearing

Anki caches compiled Python bytecode. Delete `__pycache__/` folders and restart Anki.

### Import errors

Make sure your symlink/copy includes the `libs/` directory and that `__init__.py` is at the root of the add-on folder.

### HTTP server not starting

Check if the port is already in use:
```bash
lsof -i :51361  # macOS/Linux
netstat -ano | findstr :51361  # Windows
```

Change the port in Preferences or stop the conflicting process.

## Contributing

Contributions are welcome! Please:

1. Open an issue to discuss major changes
2. Keep changes focused — one feature per PR
3. Update docs (`README.md`, `docs/`) for user-facing changes
4. Test on Anki 2.1.45+ (the minimum supported version)
