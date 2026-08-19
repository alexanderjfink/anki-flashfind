# Changelog

All notable changes to FlashFind for Anki.

## [1.0.0] — 2026-08-19

### Added
- Initial release
- Three-tier search algorithm (phrase → proximity → fuzzy)
- Quoted exact-phrase search: `"field of the possible"`
- Cloze syntax stripping (`{{c1::word}}` → `word`)
- Global hotkey (`Ctrl+O`) works across all Anki windows via QApplication event filter
- Floating dark-themed search modal with keyboard navigation
- Field weighting (boost first field)
- HTTP API server with `/search` and `/health` endpoints
- Preferences panel with HTTP server settings
- Bundled RapidFuzz for macOS ARM64 / Python 3.13
- Auto-refreshing index (30 min interval)
- Debug note by ID tool
