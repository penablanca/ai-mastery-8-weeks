"""
Three03Lab Legal & Compliance Agent
────────────────────────────────────
Run:  python agent.py

What it does:
  1. Reads your legal documents from Google Docs
  2. Sends each document to Claude for analysis against the rules that apply
     specifically to Three03Lab (COPPA, FTC, WV law, App Store, billing)
  3. Synthesizes a final gap report across all documents
  4. Emails the report to you

Requirements:
  - .env file (copy from env.example and fill in your values)
  - credentials.json (Google service account key — see gdocs.py for setup)
  - pip install -r requirements.txt
"""

import os
import sys
import json
import smtplib
import textwrap
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import anthropic
from dotenv import load_dotenv

from gdocs import fetch_all_docs

# ── Load environment ────────────────────────────────────────────────────────────

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
SMTP_HOST         = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT         = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER         = os.getenv("SMTP_USER", "")
SMTP_PASSWORD     = os.getenv("SMTP_PASSWORD", "")
REPORT_TO         = os.getenv("REPORT_TO", "")


# ── Three03Lab product context (fed to Claude as system prompt) ─────────────────

PRODUCT_CONTEXT = """
You are the dedicated legal and compliance advisor for Three03Lab, a children's
edtech SaaS company. Here is everything you need to know about the product:

COMPANY & PRODUCT
- Name: Three03Lab
- State of incorporation: West Virginia (WV)
- Product: Supplemental K-8 learning platform for children
- Audience: Children ages 5–14 (grades K–8), parents are the buyers
- Delivery: Web app only (no native mobile app yet)
- Curriculum: Aligned to West Virginia Core Standards
- Launch target: August 2026, West Virginia market first

BUSINESS MODEL
- Subscription SaaS, billed monthly or annually
- Pricing: Math or ELA at $9.99/mo (child 1), $7.49/mo (child 2+)
           Bundle (Math + ELA) at $15.99/mo (child 1), $11.99/mo (child 2+)
           Annual options available
- Free trial: 14 days, NO credit card required
- After trial: hard paywall on Day 15, all data preserved 90 days

LEGAL EXPOSURE — HIGH PRIORITY AREAS
1. COPPA (Children's Online Privacy Protection Act)
   - Applies because users are children under 13
   - Requires: verifiable parental consent before collecting any child data,
     clear privacy notice to parents, right to delete child data, no
     behavioral advertising to children
   - Penalties: up to $51,744 per violation per child

2. FTC Negative Option / Click-to-Cancel Rule (2024)
   - Applies because of free trial → paid subscription model
   - Requires: clear pre-signup disclosure of trial terms and what happens
     on Day 15, cancellation must be as easy as signup (same number of steps)

3. West Virginia Consumer Protection Act
   - Applies to digital subscription businesses operating in WV
   - Requires: honest advertising, clear refund/cancellation terms

4. Apple App Store Kids Category (for future mobile)
   - No behavioral advertising, no third-party analytics, parental gate
     required for any external links or purchases

5. Email / marketing compliance
   - CAN-SPAM for marketing emails
   - Any emails to parents about child progress are transactional,
     not marketing — important distinction

YOUR TASK
When analyzing a document, be specific and actionable. Do not give generic
legal advice. Reference Three03Lab's actual product and business model.
Flag every gap, missing clause, or ambiguous language that creates legal risk.
Rate each finding as: CRITICAL (fix before launch) / IMPORTANT (fix soon) / LOW (minor).
"""


# ── Per-document analysis ───────────────────────────────────────────────────────

DOCUMENT_PROMPTS = {
    "Privacy Policy": """
Analyze this Privacy Policy for Three03Lab against the following requirements:

COPPA REQUIREMENTS (highest priority — children's data):
□ Is there a dedicated Children's Privacy section?
□ Does it describe exactly what data is collected from children?
□ Does it explain how child data is used (and what it is NOT used for)?
□ Does it describe parental rights: access, correction, deletion of child data?
□ Does it provide a contact method for parents to exercise these rights?
□ Does it state that child data is not sold or shared with third parties for advertising?
□ Is there a verifiable parental consent mechanism described?
□ Does it cover data retention and deletion timelines?

GENERAL REQUIREMENTS:
□ Is there a "Last updated" date?
□ Does it list all third-party services used (Stripe, analytics, email providers)?
□ Is the language plain English, not legalese?
□ Is there a governing law clause (should be West Virginia)?
□ Does it cover cookies and tracking?
□ Is there a process described for policy change notification?

For each item: state whether it is PRESENT, MISSING, or AMBIGUOUS.
Then give an overall risk rating and a prioritized action list.
""",
    "Terms Of Service": """
Analyze this Terms of Service for Three03Lab against the following requirements:

SUBSCRIPTION & BILLING (FTC compliance):
□ Is the 14-day free trial clearly described, including what happens on Day 15?
□ Are the pricing tiers (Math, ELA, Bundle, per-child discounts) clearly stated?
□ Is the cancellation process described and is it clearly as easy as signing up?
□ Is the auto-renewal disclosure present and prominent (not buried)?
□ Is the refund policy clearly stated?
□ Is there a billing dispute process?

CHILDREN & PARENTAL CONSENT:
□ Is there a minimum age requirement or parental consent requirement stated?
□ Are parents identified as the contracting party (not the child)?
□ Is there a COPPA reference or children's data section?

GENERAL REQUIREMENTS:
□ Is there a limitation of liability clause?
□ Is there an indemnification clause?
□ Is there a dispute resolution / arbitration clause?
□ Is governing law stated as West Virginia?
□ Is there an acceptable use policy?
□ Is there a termination clause (when Three03Lab can close an account)?
□ Is there an intellectual property clause (who owns the content)?

For each item: state whether it is PRESENT, MISSING, or AMBIGUOUS.
Then give an overall risk rating and a prioritized action list.
""",
    "Coppa Notice": """
Analyze this COPPA Direct Notice to Parents for Three03Lab.

A COPPA Direct Notice is a separate, plain-language document sent directly to parents
before any data is collected from their child. It is different from the Privacy Policy.

REQUIRED ELEMENTS (FTC COPPA rule 312.4):
□ Name and contact information of the operator (Three03Lab)
□ Description of what information is collected from children
□ How the information is used
□ Whether the information is disclosed to third parties, and if so, to whom and for what purpose
□ That the parent can review the child's personal information
□ That the parent can refuse to permit further use or collection of the child's information
□ That the parent can request deletion of the child's information
□ The procedures for exercising these parental rights
□ That the operator may not condition a child's participation on disclosing more information than is reasonably necessary

LANGUAGE REQUIREMENTS:
□ Is the notice written in plain English (not legalese)?
□ Is it short enough that a parent will actually read it?
□ Is it clearly distinct from the general Privacy Policy?

For each item: state whether it is PRESENT, MISSING, or AMBIGUOUS.
Then give an overall risk rating and a prioritized action list.
""",
    "default": """
Analyze this document for Three03Lab's legal compliance.

Consider:
1. Does it serve its stated purpose clearly and completely?
2. Are there any COPPA implications given Three03Lab's children's audience?
3. Are there any FTC negative option / subscription billing implications?
4. Are there any West Virginia-specific legal considerations?
5. Is the language clear and enforceable?
6. What is missing that creates legal risk?

Rate each finding as CRITICAL / IMPORTANT / LOW.
Give a prioritized action list.
"""
}


def analyze_document(client: anthropic.Anthropic, doc: dict) -> dict:
    """
    Send a single document to Claude for analysis.
    Returns a dict with the document name and Claude's analysis.
    """
    # Pick the right prompt for this document type
    doc_name = doc["name"]
    prompt_key = next(
        (k for k in DOCUMENT_PROMPTS if k.lower() in doc_name.lower()),
        "default"
    )
    specific_prompt = DOCUMENT_PROMPTS[prompt_key]

    user_message = f"""
Document name: {doc["name"]}
Google Docs title: {doc["title"]}

--- DOCUMENT CONTENT START ---
{doc["content"]}
--- DOCUMENT CONTENT END ---

{specific_prompt}

Structure your response with these sections:
## Summary
One paragraph overall assessment.

## Findings
List every finding as:
[CRITICAL/IMPORTANT/LOW] Item name — explanation

## What is missing
Bullet list of anything required that is absent from the document.

## Recommended actions
Numbered list, ordered by priority (most urgent first).
"""

    print(f"\n   Analyzing: {doc['name']}...")
    message = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=2000,
        system=PRODUCT_CONTEXT,
        messages=[{"role": "user", "content": user_message}]
    )

    analysis = message.content[0].text
    print(f"   ✓ Analysis complete ({len(analysis):,} characters)")

    return {
        "name": doc["name"],
        "title": doc["title"],
        "analysis": analysis,
    }


# ── Cross-document synthesis ────────────────────────────────────────────────────

def synthesize_report(client: anthropic.Anthropic, analyses: list[dict], docs_fetched: list[dict]) -> str:
    """
    After analyzing each document individually, ask Claude to synthesize
    a final executive report across all documents.
    """
    doc_names_analyzed = [a["name"] for a in analyses]

    # Build the synthesis prompt
    all_analyses = ""
    for a in analyses:
        all_analyses += f"\n\n=== {a['name']} ===\n{a['analysis']}"

    # Identify documents that were supposed to exist but didn't
    expected_docs = ["Privacy Policy", "Terms Of Service", "Coppa Notice"]
    missing_docs = [d for d in expected_docs if not any(d.lower() in name.lower() for name in doc_names_analyzed)]

    missing_note = ""
    if missing_docs:
        missing_note = f"\n\nIMPORTANT: The following documents were NOT provided for analysis (either not yet written or not configured): {', '.join(missing_docs)}. Flag these as CRITICAL gaps in your synthesis."

    synthesis_prompt = f"""
Based on the individual document analyses below, write an executive compliance report for Three03Lab.
{missing_note}

INDIVIDUAL ANALYSES:
{all_analyses}

Write the synthesis report with these sections:

## Overall compliance status
One-sentence verdict (e.g. "Three03Lab is NOT launch-ready from a legal standpoint" or "Three03Lab is substantially compliant with X gaps remaining").

## Critical blockers (must fix before August 2026 launch)
Items that would expose Three03Lab to immediate legal risk if launched today.

## Important gaps (fix within 30 days of launch)
Items that create risk but are not immediate blockers.

## Cross-document gaps
Issues that span multiple documents or are missing from everything (e.g. COPPA consent mechanism mentioned in ToS but not implemented in Privacy Policy).

## Top 5 actions this week
Specific, actionable steps ordered by urgency.

## Documents still needed
Any required legal documents that were not analyzed (not yet written).

Keep the report direct and specific to Three03Lab. No generic advice.
"""

    print("\n   Synthesizing final report...")
    message = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=2000,
        system=PRODUCT_CONTEXT,
        messages=[{"role": "user", "content": synthesis_prompt}]
    )

    return message.content[0].text


# ── Email delivery ──────────────────────────────────────────────────────────────

def send_email(subject: str, html_body: str, plain_body: str) -> None:
    """Send the compliance report via Gmail SMTP."""
    if not all([SMTP_USER, SMTP_PASSWORD, REPORT_TO]):
        print("\n⚠  Email not configured — printing report to terminal instead.\n")
        print(plain_body)
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = SMTP_USER
    msg["To"]      = REPORT_TO

    msg.attach(MIMEText(plain_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, REPORT_TO, msg.as_string())


def build_html_email(analyses: list[dict], synthesis: str, run_time: str) -> str:
    """Wrap the report in clean HTML for email rendering."""

    def md_to_html(text: str) -> str:
        """Minimal markdown → HTML converter for the email."""
        lines = text.split("\n")
        html_lines = []
        in_list = False
        for line in lines:
            if line.startswith("## "):
                if in_list:
                    html_lines.append("</ul>")
                    in_list = False
                html_lines.append(f'<h2 style="color:#1a1a2e;font-size:16px;margin:24px 0 8px;border-bottom:1px solid #e5e7eb;padding-bottom:6px;">{line[3:]}</h2>')
            elif line.startswith("# "):
                html_lines.append(f'<h1 style="color:#1a1a2e;font-size:20px;margin:0 0 16px;">{line[2:]}</h1>')
            elif line.startswith("- ") or line.startswith("• "):
                if not in_list:
                    html_lines.append('<ul style="margin:4px 0 12px;padding-left:20px;">')
                    in_list = True
                html_lines.append(f'<li style="margin-bottom:6px;line-height:1.6;">{line[2:]}</li>')
            elif line and line[0].isdigit() and ". " in line[:4]:
                if not in_list:
                    html_lines.append('<ol style="margin:4px 0 12px;padding-left:20px;">')
                    in_list = True
                html_lines.append(f'<li style="margin-bottom:6px;line-height:1.6;">{line[line.index(". ")+2:]}</li>')
            else:
                if in_list:
                    html_lines.append("</ul>")
                    in_list = False
                if line.strip():
                    # Colorize severity labels
                    line = line.replace("[CRITICAL]", '<span style="background:#fee2e2;color:#991b1b;padding:1px 6px;border-radius:4px;font-size:12px;font-weight:600;">CRITICAL</span>')
                    line = line.replace("[IMPORTANT]", '<span style="background:#fef3c7;color:#92400e;padding:1px 6px;border-radius:4px;font-size:12px;font-weight:600;">IMPORTANT</span>')
                    line = line.replace("[LOW]", '<span style="background:#d1fae5;color:#065f46;padding:1px 6px;border-radius:4px;font-size:12px;font-weight:600;">LOW</span>')
                    html_lines.append(f'<p style="margin:4px 0;line-height:1.7;">{line}</p>')
                else:
                    html_lines.append('<div style="height:6px;"></div>')
        if in_list:
            html_lines.append("</ul>")
        return "\n".join(html_lines)

    doc_sections = ""
    for a in analyses:
        doc_sections += f"""
        <div style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:8px;padding:20px;margin-bottom:20px;">
            <h2 style="margin:0 0 4px;font-size:16px;color:#1a1a2e;">{a["name"]}</h2>
            <p style="margin:0 0 16px;font-size:12px;color:#6b7280;">Google Doc: {a["title"]}</p>
            {md_to_html(a["analysis"])}
        </div>
        """

    return f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="UTF-8"></head>
    <body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;max-width:700px;margin:0 auto;padding:20px;color:#1a1a2e;font-size:14px;">

        <div style="border-bottom:3px solid #534AB7;padding-bottom:16px;margin-bottom:24px;">
            <h1 style="margin:0;font-size:22px;">Three03Lab — Legal & Compliance Report</h1>
            <p style="margin:6px 0 0;color:#6b7280;font-size:13px;">Generated {run_time} · {len(analyses)} document(s) analyzed</p>
        </div>

        <div style="background:#eef2ff;border-left:4px solid #534AB7;padding:16px 20px;border-radius:0 8px 8px 0;margin-bottom:28px;">
            <h2 style="margin:0 0 8px;font-size:15px;color:#3730a3;">Executive synthesis</h2>
            {md_to_html(synthesis)}
        </div>

        <h2 style="font-size:16px;margin:0 0 12px;color:#1a1a2e;">Document-by-document analysis</h2>
        {doc_sections}

        <p style="margin-top:32px;font-size:12px;color:#9ca3af;border-top:1px solid #e5e7eb;padding-top:16px;">
            This report is AI-generated guidance, not legal advice. Consult a licensed attorney for final decisions,
            especially on COPPA compliance. · Three03Lab Legal Agent
        </p>
    </body>
    </html>
    """


def build_plain_email(analyses: list[dict], synthesis: str, run_time: str) -> str:
    """Plain text fallback for email clients that don't render HTML."""
    lines = [
        "THREE03LAB — LEGAL & COMPLIANCE REPORT",
        f"Generated: {run_time}",
        f"Documents analyzed: {len(analyses)}",
        "=" * 60,
        "",
        "EXECUTIVE SYNTHESIS",
        "-" * 40,
        synthesis,
        "",
        "=" * 60,
        "DOCUMENT-BY-DOCUMENT ANALYSIS",
        "=" * 60,
    ]
    for a in analyses:
        lines += [
            "",
            f"DOCUMENT: {a['name']}",
            f"Title: {a['title']}",
            "-" * 40,
            a["analysis"],
        ]
    lines += [
        "",
        "-" * 60,
        "This report is AI-generated guidance, not legal advice.",
        "Consult a licensed attorney for final decisions.",
    ]
    return "\n".join(lines)


# ── Main ────────────────────────────────────────────────────────────────────────

def main():
    print("\n╔══════════════════════════════════════════════════════╗")
    print("║   Three03Lab Legal & Compliance Agent               ║")
    print("╚══════════════════════════════════════════════════════╝\n")

    # Validate environment
    if not ANTHROPIC_API_KEY:
        sys.exit("✗ ANTHROPIC_API_KEY is not set in .env — cannot continue.")

    run_time = datetime.now().strftime("%B %d, %Y at %I:%M %p")

    # Step 1: Fetch documents from Google Docs
    print("── Step 1: Fetching documents from Google Docs ──────────")
    docs = fetch_all_docs(dict(os.environ))

    if not docs:
        print("\n✗ No documents were fetched. Check your GDOC_*_ID values in .env")
        print("  You can still run the agent once you have at least one document ID configured.")
        sys.exit(1)

    print(f"\n   {len(docs)} document(s) ready for analysis.\n")

    # Step 2: Analyze each document
    print("── Step 2: Analyzing documents ──────────────────────────")
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    analyses = []
    for doc in docs:
        result = analyze_document(client, doc)
        analyses.append(result)

    # Step 3: Synthesize final report
    print("\n── Step 3: Synthesizing executive report ─────────────────")
    synthesis = synthesize_report(client, analyses, docs)

    # Step 4: Send email
    print("\n── Step 4: Sending report ────────────────────────────────")
    subject = f"Three03Lab Compliance Report — {datetime.now().strftime('%b %d, %Y')}"
    html_body  = build_html_email(analyses, synthesis, run_time)
    plain_body = build_plain_email(analyses, synthesis, run_time)

    send_email(subject, html_body, plain_body)

    if SMTP_USER and SMTP_PASSWORD and REPORT_TO:
        print(f"   ✓ Report sent to {REPORT_TO}")

    print("\n╔══════════════════════════════════════════════════════╗")
    print("║   Done.                                              ║")
    print("╚══════════════════════════════════════════════════════╝\n")


if __name__ == "__main__":
    main()
