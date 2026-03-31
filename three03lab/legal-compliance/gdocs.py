"""
gdocs.py — Fetch document text from Google Docs, Sheets, and Slides.

Authentication uses a service account JSON key (credentials.json).
No OAuth browser flow needed — just a file you download once from Google Cloud.

Setup (one-time, ~5 minutes):
  1. Go to https://console.cloud.google.com/
  2. Create a project (or use existing)
  3. Enable: Google Docs API, Google Sheets API, Google Slides API
  4. Create a Service Account → download the JSON key → save as credentials.json
     in the same folder as this script
  5. Open each Google file → Share → paste the service account email → Viewer access

In your .env, prefix variables by file type:
  GDOC_PRIVACY_POLICY_ID=...        ← Google Doc
  GSHEET_COMPLIANCE_TRACKER_ID=...  ← Google Sheet
  GSLIDE_PITCH_DECK_ID=...          ← Google Slides
"""

import os
from google.oauth2 import service_account
from googleapiclient.discovery import build


SCOPES = [
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/presentations.readonly",
]
CREDENTIALS_FILE = os.path.join(os.path.dirname(__file__), "credentials.json")


def _get_credentials():
    if not os.path.exists(CREDENTIALS_FILE):
        raise FileNotFoundError(
            "credentials.json not found.\n"
            "Download your service account key from Google Cloud Console\n"
            "and save it as credentials.json in the same folder as this script.\n"
            "See the docstring in gdocs.py for step-by-step instructions."
        )
    return service_account.Credentials.from_service_account_file(
        CREDENTIALS_FILE, scopes=SCOPES
    )


# ── Google Docs ─────────────────────────────────────────────────────────────────

def _fetch_doc(doc_id: str) -> tuple[str, str]:
    """Fetch a Google Doc. Returns (title, plain_text)."""
    service = build("docs", "v1", credentials=_get_credentials())
    doc = service.documents().get(documentId=doc_id.strip()).execute()
    title = doc.get("title", "Untitled")

    parts = []
    for block in doc.get("body", {}).get("content", []):
        paragraph = block.get("paragraph")
        if not paragraph:
            continue
        line = ""
        for element in paragraph.get("elements", []):
            text_run = element.get("textRun")
            if text_run:
                line += text_run.get("content", "")
        parts.append(line)

    return title, "".join(parts)


# ── Google Sheets ───────────────────────────────────────────────────────────────

def _fetch_sheet(sheet_id: str) -> tuple[str, str]:
    """
    Fetch a Google Sheet. Returns (title, text).
    Reads all sheets and formats them as plain text tables.
    """
    service = build("sheets", "v4", credentials=_get_credentials())
    spreadsheet = service.spreadsheets().get(spreadsheetId=sheet_id.strip()).execute()
    title = spreadsheet.get("properties", {}).get("title", "Untitled")

    parts = []
    for sheet in spreadsheet.get("sheets", []):
        sheet_name = sheet.get("properties", {}).get("title", "Sheet")
        parts.append(f"\n=== Sheet: {sheet_name} ===\n")

        result = service.spreadsheets().values().get(
            spreadsheetId=sheet_id.strip(),
            range=sheet_name
        ).execute()

        rows = result.get("values", [])
        for row in rows:
            parts.append("\t".join(str(cell) for cell in row))
        parts.append("")

    return title, "\n".join(parts)


# ── Google Slides ───────────────────────────────────────────────────────────────

def _fetch_slide(slide_id: str) -> tuple[str, str]:
    """
    Fetch a Google Slides presentation. Returns (title, text).
    Extracts all text from every slide.
    """
    service = build("slides", "v1", credentials=_get_credentials())
    presentation = service.presentations().get(
        presentationId=slide_id.strip()
    ).execute()
    title = presentation.get("title", "Untitled")

    parts = []
    for i, slide in enumerate(presentation.get("slides", []), 1):
        parts.append(f"\n=== Slide {i} ===")
        for element in slide.get("pageElements", []):
            shape = element.get("shape", {})
            text_content = shape.get("text", {})
            for text_elem in text_content.get("textElements", []):
                text_run = text_elem.get("textRun")
                if text_run:
                    content = text_run.get("content", "").strip()
                    if content:
                        parts.append(content)

    return title, "\n".join(parts)


# ── Router ──────────────────────────────────────────────────────────────────────

def _human_name(env_key: str, prefix: str, suffix: str = "_ID") -> str:
    """
    Derive a readable document name from an env var key.
    e.g. GDOC_PRIVACY_POLICY_ID  → "Privacy Policy"
         GSHEET_COMPLIANCE_TRACKER_ID → "Compliance Tracker"
    """
    return (
        env_key
        .removeprefix(prefix)
        .removesuffix(suffix)
        .replace("_", " ")
        .title()
    )


def fetch_all_docs(env_vars: dict) -> list[dict]:
    """
    Read all GDOC_*, GSHEET_*, and GSLIDE_* variables from env_vars,
    fetch each file, and return a list of dicts:
      { "name": str, "type": str, "doc_id": str, "title": str, "content": str }

    Files with empty IDs are skipped with a warning.
    """
    docs = []

    handlers = [
        ("GDOC_",   "_ID", "Google Doc",   _fetch_doc),
        ("GSHEET_", "_ID", "Google Sheet", _fetch_sheet),
        ("GSLIDE_", "_ID", "Google Slide", _fetch_slide),
    ]

    found_any = False
    for prefix, suffix, type_label, fetcher in handlers:
        matching = {
            k: v for k, v in env_vars.items()
            if k.startswith(prefix) and k.endswith(suffix)
        }
        for key, doc_id in matching.items():
            found_any = True
            name = _human_name(key, prefix, suffix)

            if not doc_id or not doc_id.strip():
                print(f"⚠  Skipping {name} ({type_label}) — no ID set in .env")
                continue

            try:
                print(f"   Fetching: {name} ({type_label}) — {doc_id[:20]}...")
                title, content = fetcher(doc_id)
                docs.append({
                    "name": name,
                    "type": type_label,
                    "doc_id": doc_id,
                    "title": title,
                    "content": content,
                })
                print(f"   ✓ {title} ({len(content):,} characters)")
            except Exception as e:
                print(f"   ✗ Failed to fetch {name}: {e}")

    if not found_any:
        print(
            "⚠  No GDOC_*, GSHEET_*, or GSLIDE_* variables found in .env\n"
            "   Add at least one document ID to get started."
        )

    return docs
