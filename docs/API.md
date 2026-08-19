# FlashFind HTTP API Reference

FlashFind exposes a localhost-only REST API for external tools, browser extensions, scripts, and automation workflows. The server binds to `127.0.0.1` — it is **not accessible from other machines on your network**.

## Configuration

Enable/disable the server and change the port in **Tools → FlashFind Preferences... → HTTP API Server**.

| Setting | Default | Range |
|---------|---------|-------|
| Enable HTTP server | On | On / Off |
| Port | 52468 | 1024–65535 |

When enabled, the server starts automatically when Anki loads. If the port is already in use, FlashFind logs an error to the console but continues running otherwise normally.

## Base URL

```
http://127.0.0.1:52468
```

All responses are `Content-Type: application/json` with CORS headers (`Access-Control-Allow-Origin: *`) so browser-based tools can call the API without proxying.

---

## Endpoints

### `GET /search?q=<query>`

Search your Anki collection and return ranked results.

#### Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `q` | string | **Yes** | Search query. Supports the same syntax as the modal: quoted phrases (`"exact phrase"`) and unquoted words. |

#### Example Request

```bash
curl "http://127.0.0.1:52468/search?q=%22field+of+the+possible%22"
```

#### Example Response (200 OK)

```json
{
  "query": "\"field of the possible\"",
  "count": 5,
  "results": [
    {
      "nid": 1781805823917,
      "title": "Integrating AI into the already entrenched structures...",
      "subtitle": "Deck: Evergreen  |  ...the field of the possible to the field...",
      "deck": "Evergreen",
      "tags": [],
      "score": 1271,
      "matched_field": "Text"
    },
    {
      "nid": 1421059817938,
      "title": "The field of the probable",
      "subtitle": "Deck: Philosophy  |  ...field of the probable...",
      "deck": "Philosophy",
      "tags": ["philosophy", "epistemology"],
      "score": 1150,
      "matched_field": "Front"
    }
  ]
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `query` | string | The query string as received |
| `count` | integer | Number of results returned |
| `results` | array | Ranked list of matching notes |
| `results[].nid` | integer | Anki note ID |
| `results[].title` | string | Primary display text (matched field or first field) |
| `results[].subtitle` | string | Deck, tags, and contextual excerpt |
| `results[].deck` | string | Deck name |
| `results[].tags` | array of strings | Note tags |
| `results[].score` | number | Internal ranking score (higher = better) |
| `results[].matched_field` | string | Field name that best matched the query |

#### Error Responses

| Status | Body | Cause |
|--------|------|-------|
| `400` | `{"error": "Missing query parameter: ?q=your+search"}` | No `q` parameter provided |
| `503` | `{"error": "Search engine not initialized"}` | Index hasn't been built yet (collection not loaded) |

---

### `GET /health`

Check whether the server is running and how many notes are indexed.

#### Example Request

```bash
curl "http://127.0.0.1:52468/health"
```

#### Example Response (200 OK)

```json
{
  "status": "ok",
  "indexed_notes": 12453
}
```

#### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `status` | string | Always `"ok"` when the server is up |
| `indexed_notes` | integer | Number of notes currently in the search index |

---

## JavaScript / Browser Usage

Because the API sends CORS headers, you can call it directly from a browser extension or userscript:

```javascript
async function searchFlashFind(query) {
  const url = `http://127.0.0.1:52468/search?q=${encodeURIComponent(query)}`;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return await response.json();
}

searchFlashFind('"field of the possible"')
  .then(data => console.log(data.results))
  .catch(err => console.error(err));
```

## Python Usage

```python
import requests

def search_flashfind(query):
    r = requests.get("http://127.0.0.1:52468/search", params={"q": query})
    r.raise_for_status()
    return r.json()

data = search_flashfind('"field of the possible"')
for note in data["results"]:
    print(f"{note['nid']}: {note['title']} (score: {note['score']})")
```

## Opening a Result in Anki

The API returns note IDs (`nid`). To open a note in Anki's Card Browser:

1. Use Anki's built-in URL scheme:
   ```
   anki://x-callback-url/browser?search=nid:1781805823917
   ```
   (This requires the Anki app to handle the `anki://` protocol, which it does by default on macOS and Windows.)

2. Or programmatically open the browser from within an Anki add-on:
   ```python
   from aqt.browser import Browser
   browser = Browser(mw)
   browser.show()
   browser.search_for("nid:1781805823917")
   ```

## Security Notes

- The server binds **only** to `127.0.0.1` (localhost). It cannot be accessed from other devices on your network.
- No authentication is required — anyone with access to your local machine can query the API.
- The server reads from your search index, which is already in memory. It does **not** write to your collection or modify any data.
- The server is automatically stopped when Anki quits.
