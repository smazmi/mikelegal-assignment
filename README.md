# Smart Legal Document Manager — Submission Notes

## User Guide

### Setup

```bash
# Start everything with Docker
docker compose up --build

# Or run locally
docker compose up -d        # just the DB
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

API is live at `http://localhost:8000` — interactive docs at `http://localhost:8000/docs`.

---

### 1. Creating a Document

**POST** `/api/v1/documents/`

```json
{
  "title": "NDA Agreement",
  "content": "Party A agrees to keep all information confidential.\nDuration: 2 years.\nGoverned by New York law.",
  "created_by": "alice@firm.com",
  "change_summary": "Initial draft"
}
```

Returns the document with its first version already attached. Every version automatically records who created it and when — no extra input needed.

---

### 2. Saving a New Version

**POST** `/api/v1/documents/{id}/versions`

```json
{
  "content": "Party A and Party B agree to keep all information confidential.\nDuration: 5 years.\nGoverned by California law.\nPenalty clause: $10,000 for breach.",
  "created_by": "bob@firm.com",
  "change_summary": "Extended duration, changed jurisdiction, added penalty"
}
```

The old version is never touched. Each save creates a new numbered snapshot.

> If you submit content identical to the current version, the API returns `409 Conflict` — no duplicate version is created.

---

### 3. Comparing Two Versions

**POST** `/api/v1/documents/{id}/diff`

```json
{
  "version_from": 1,
  "version_to": 2
}
```

The response breaks down every line with a `change_type` of `added`, `removed`, `replaced`, or `unchanged`, alongside the before/after content and line numbers for both versions. A `summary` field gives a plain-English overview like:

> _"2 lines added, 1 line removed, 1 line replaced. Overall change: 50.0% of content."_

---

### 4. Updating the Document Title

**PATCH** `/api/v1/documents/{id}`

```json
{
  "title": "NDA Agreement — Final Revised"
}
```

Only the title is updated. No new version is created. Useful for fixing typos or renaming without polluting the version history.

---

### 5. Deleting a Single Version

**DELETE** `/api/v1/documents/{id}/versions/{version_number}`

Soft-deletes the version — it stays in the database with `is_deleted: true` but is excluded from normal responses. The rest of the document history is untouched.

> The API will refuse to delete the last remaining version of a document. You'd need to delete the whole document instead.

---

### 6. Deleting a Document

**DELETE** `/api/v1/documents/{id}`

Soft-deletes the document and all its versions. The document disappears from listings and returns `404` on direct access. The data is still in the database if it ever needs to be recovered at the DB level.

---

### Running the Test Suite

Make sure the server is running, then:

```bash
uv run pytest tests/ -v
```

All 34 tests should pass in under a second.

---

## How the Comparison Logic Works

The diff is built on Python's standard library `difflib.SequenceMatcher`, which uses the Ratcliff/Obershelp algorithm to find the longest common subsequences between two inputs.

Both document versions are split into arrays of lines. The matcher then produces a list of "opcodes" describing how to transform the first array into the second:

| Opcode    | Meaning                                            |
| --------- | -------------------------------------------------- |
| `equal`   | Lines are the same on both sides                   |
| `insert`  | Lines were added in the new version                |
| `delete`  | Lines were removed from the old version            |
| `replace` | A block of lines was swapped for a different block |

Each opcode maps to our `DiffLine` schema, which carries the `change_type`, the content on both sides, and the line number in both the before and after documents. The `replace` case is handled carefully — lines are paired up one-to-one first, and any leftover lines in the longer chunk fall through as pure inserts or deletes.

From the total number of changed lines we compute a `change_ratio` (a value between 0 and 1). This ratio drives the notification system: if the ratio exceeds the configured threshold (default 5%), a background notification fires. A change of just whitespace or a single character will typically fall below this threshold and won't generate noise.

The decision to use `difflib` over a third-party library was deliberate — it's part of the standard library, battle-tested, and produces output that maps cleanly to a structured API response rather than a raw unified diff string that a frontend would have to parse itself.
