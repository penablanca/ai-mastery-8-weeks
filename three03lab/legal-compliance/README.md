# Three03Lab — Legal & Compliance Agent

Reads your legal documents from Google Docs, analyzes them against COPPA,
FTC, WV law, and your product rules, and emails you a gap report.

Run it: `python agent.py`

---

## Setup (one time, ~20 minutes)

### 1. Install Python dependencies

Create and activate a virtual environment first (required on modern Macs):
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

> **Every time you come back to run the agent in a new terminal session, you'll need to run `source venv/bin/activate` first before `python agent.py`.**

### 2. Get your Anthropic API key

1. Go to https://console.anthropic.com/
2. Create an API key
3. Copy it — you'll paste it into `.env` in step 5

---

### 3. Set up Google Docs access (service account)

This lets the agent read your Google Docs without you having to log in every time.

**a. Create a Google Cloud project**
1. Go to https://console.cloud.google.com/
2. Click "New Project" → name it "three03lab-agent" → Create

**b. Enable the Google Docs API**
1. In your project, go to "APIs & Services" → "Library"
2. Search for "Google Docs API" → click it → Enable

**c. Create a service account**
1. Go to "APIs & Services" → "Credentials"
2. Click "Create Credentials" → "Service Account"
3. Name: `three03lab-agent` → Create and Continue → Done

**d. Download the key**
1. Click on the service account you just created
2. Go to the "Keys" tab
3. Click "Add Key" → "Create new key" → JSON → Create
4. A JSON file downloads automatically
5. **Rename it to `credentials.json` and put it in the same folder as `agent.py`**

**e. Share your Google Docs with the service account**
1. Open `credentials.json` — find the `"client_email"` field (looks like `three03lab-agent@your-project.iam.gserviceaccount.com`)
2. Open each Google Doc you want the agent to read
3. Click Share → paste the service account email → set to Viewer → Done

---

### 4. Get your Google Doc IDs

For each document, open it in your browser. The URL looks like:
```
https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrStUvWxYz1234567890/edit
                                   ↑ this is the document ID
```

Copy the ID between `/d/` and `/edit`.

---

### 5. Configure your `.env` file

```bash
cp env.example .env
```

Open `.env` and fill in:

```
ANTHROPIC_API_KEY=sk-ant-your-key-here

GDOC_PRIVACY_POLICY_ID=your-privacy-policy-doc-id
GDOC_TERMS_OF_SERVICE_ID=your-tos-doc-id
GDOC_COPPA_NOTICE_ID=your-coppa-notice-doc-id

SMTP_USER=your@gmail.com
SMTP_PASSWORD=your-gmail-app-password
REPORT_TO=your@gmail.com
```

**Gmail App Password** (required — don't use your real password):
1. Go to https://myaccount.google.com/apppasswords
2. Select app: "Mail", device: "Mac" (or whatever) → Generate
3. Copy the 16-character password into `SMTP_PASSWORD`

**Don't have a document yet?** Leave the ID blank — the agent will skip it
and flag the missing document in the report.

---

### 6. Run it

```bash
python agent.py
```

You'll see step-by-step output in your terminal and receive the report by email.

---

## How to add a new document

1. Create the Google Doc
2. Share it with your service account email (see step 3e above)
3. Copy its document ID from the URL
4. Add a line to your `.env`:
   ```
   GDOC_YOUR_DOCUMENT_NAME_ID=the-doc-id
   ```
   The variable name must start with `GDOC_` and end with `_ID`.
   The middle part becomes the document's display name in the report
   (e.g. `GDOC_REFUND_POLICY_ID` → "Refund Policy").

---

## How to schedule it (optional)

If you later want this to run automatically (e.g. every Monday morning),
use your Mac's built-in scheduler:

```bash
# Open your crontab
crontab -e

# Add this line to run every Monday at 8am:
0 8 * * 1 cd /path/to/three03lab_agent && python agent.py
```

---

## File structure

```
three03lab_agent/
├── agent.py          ← main script (run this)
├── gdocs.py          ← Google Docs fetcher
├── requirements.txt  ← Python dependencies
├── env.example       ← copy to .env and fill in
├── .env              ← your secrets (never commit this)
├── credentials.json  ← Google service account key (never commit this)
└── README.md         ← this file
```

---

## What the report covers

For each document, the agent checks:

**Privacy Policy**
- COPPA children's data section (required — you collect data from under-13s)
- Parental rights (access, correction, deletion)
- Third-party data sharing disclosures
- Governing law (West Virginia)
- Contact information for parents

**Terms of Service**
- 14-day free trial disclosure (FTC requirement)
- Auto-renewal and cancellation terms (FTC Negative Option Rule)
- Per-child pricing clearly stated
- Limitation of liability
- West Virginia governing law

**COPPA Direct Notice to Parents**
- All 9 required FTC elements
- Plain English language check
- Distinction from general Privacy Policy

**Cross-document synthesis**
- Overall launch readiness verdict
- Critical blockers (must fix before August 2026)
- Important gaps (fix within 30 days of launch)
- Documents still missing entirely

---

## Important note

This agent gives specific, actionable guidance based on your product and situation.
It is not a substitute for a licensed attorney. For COPPA compliance in particular,
given the potential fines ($51,744 per violation), an attorney review is strongly
recommended before launch. Consider it a $500–$2,000 investment against a
$50,000+ risk.
