"""
Resume DOCX Generator

Produces an ATS-optimized, Harvard-format .docx resume from structured data.

Design choices (research-backed):
  - Single column, reverse-chronological → highest ATS parse rate
  - Calibri 10.5 pt body, 20 pt name — matches Word / Office default
  - Section headers: 11 pt Bold ALL-CAPS with a bottom border
  - Bullet formula: Action Verb · What · How · Measurable Result
  - 0.75 in margins (standard recruiter expectation)
  - No tables, no text boxes, no graphics → pure linear text flow
  - Section order: junior → Projects before Experience; experienced → reverse
"""

import io
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


# ── XML helpers ───────────────────────────────────────────────────────────────

def _add_bottom_border(para, color: str = "222222", sz: str = "4"):
    """Attach a bottom border to a paragraph element (used for section headers)."""
    pPr = para._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), sz)
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    pBdr.append(bottom)
    pPr.append(pBdr)


# ── Building blocks ───────────────────────────────────────────────────────────

def _section_header(doc: Document, title: str) -> None:
    """Bold ALL-CAPS section header with a thin bottom rule."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(title.upper())
    run.font.name = "Calibri"
    run.font.size = Pt(11)
    run.font.bold = True
    _add_bottom_border(p)


def _role_header(doc: Document, parts: list[tuple[str, bool]]) -> None:
    """
    Single-line role/company/date header.
    parts = [(text, is_bold), ...]  — falsy texts are skipped.
    """
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(1)
    first = True
    for text, bold in parts:
        if not text:
            continue
        prefix = "" if first else "  ·  "
        run = p.add_run(prefix + text)
        run.font.name = "Calibri"
        run.font.size = Pt(10.5)
        run.font.bold = bold
        first = False


def _bullet(doc: Document, text: str) -> None:
    """Standard bullet point at 10.5 pt Calibri."""
    text = text.strip()
    if not text:
        return
    try:
        p = doc.add_paragraph(style="List Bullet")
    except KeyError:
        # Fallback if the style is missing from the template
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        text = "• " + text
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)


def _plain(doc: Document, text: str, italic: bool = False, size: float = 10.5) -> None:
    """Add a plain paragraph."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(size)
    run.font.italic = italic


# ── Section renderers ─────────────────────────────────────────────────────────

def _render_experience(doc: Document, experience: list[dict]) -> None:
    valid = [e for e in experience if e.get("company") or e.get("role")]
    if not valid:
        return
    _section_header(doc, "Work Experience")
    for exp in valid:
        _role_header(doc, [
            (exp.get("role", ""),     True),
            (exp.get("company", ""),  False),
            (exp.get("location", ""), False),
            (exp.get("dates", ""),    False),
        ])
        for bullet in exp.get("bullets", []):
            _bullet(doc, bullet)


def _render_projects(doc: Document, projects: list[dict]) -> None:
    valid = [p for p in projects if p.get("name")]
    if not valid:
        return
    _section_header(doc, "Projects")
    for proj in valid:
        _role_header(doc, [
            (proj.get("name", ""),  True),
            (proj.get("stack", ""), False),
            (proj.get("url", ""),   False),
        ])
        for bullet in proj.get("bullets", []):
            _bullet(doc, bullet)


# ── Main generator ────────────────────────────────────────────────────────────

def generate_resume_docx(data: dict) -> bytes:
    """
    Build a complete ATS-optimised resume DOCX and return raw bytes.

    Expected `data` structure (all fields optional except personal.name):
    {
      "personal":        {name, target_role, location, email, phone, linkedin, github, portfolio},
      "summary":         "...",
      "skills":          {"Languages": "...", "Frameworks & Libraries": "...", "AI / ML": "...",
                          "Cloud & DevOps": "...", "Tools": "..."},
      "experience":      [{company, role, location, dates, bullets: [...]}],
      "projects":        [{name, stack, url, bullets: [...]}],
      "education":       [{institution, degree, year, gpa}],
      "certifications":  [{name, issuer, year}],
      "experience_level": "junior" | "experienced"
    }
    """
    doc = Document()

    # ── Page setup ────────────────────────────────────────────────────────
    sec = doc.sections[0]
    sec.top_margin    = Inches(0.75)
    sec.bottom_margin = Inches(0.75)
    sec.left_margin   = Inches(0.75)
    sec.right_margin  = Inches(0.75)

    # Default Normal style → Calibri 10.5
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    personal = data.get("personal", {})

    # ── NAME ─────────────────────────────────────────────────────────────
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(personal.get("name") or "Your Name")
    r.font.name = "Calibri"
    r.font.size = Pt(20)
    r.font.bold = True

    # ── CONTACT LINE ──────────────────────────────────────────────────────
    contact_fields = [
        personal.get("location"),
        personal.get("email"),
        personal.get("phone"),
        personal.get("linkedin"),
        personal.get("github"),
        personal.get("portfolio"),
    ]
    contact = [f for f in contact_fields if f and f.strip()]
    if contact:
        cp = doc.add_paragraph(" | ".join(contact))
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.paragraph_format.space_after = Pt(4)
        for run in cp.runs:
            run.font.name = "Calibri"
            run.font.size = Pt(9.5)

    # Thick horizontal rule under contact
    hr = doc.add_paragraph()
    hr.paragraph_format.space_before = Pt(0)
    hr.paragraph_format.space_after  = Pt(4)
    _add_bottom_border(hr, color="000000", sz="10")

    # ── PROFESSIONAL SUMMARY ──────────────────────────────────────────────
    summary = (data.get("summary") or "").strip()
    if summary:
        _section_header(doc, "Professional Summary")
        p = doc.add_paragraph(summary)
        p.paragraph_format.space_after = Pt(2)
        for r in p.runs:
            r.font.name = "Calibri"
            r.font.size = Pt(10.5)

    # ── TECHNICAL SKILLS ──────────────────────────────────────────────────
    skills = data.get("skills", {})
    skill_order = [
        "Languages",
        "Frameworks & Libraries",
        "AI / ML",
        "Cloud & DevOps",
        "Tools",
    ]
    has_skills = any(skills.get(k, "").strip() for k in skill_order)
    if has_skills:
        _section_header(doc, "Technical Skills")
        for label in skill_order:
            items = skills.get(label, "").strip()
            if not items:
                continue
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after  = Pt(1)
            r_label = p.add_run(f"{label}: ")
            r_label.font.name = "Calibri"
            r_label.font.size = Pt(10.5)
            r_label.font.bold = True
            r_items = p.add_run(items)
            r_items.font.name = "Calibri"
            r_items.font.size = Pt(10.5)

    # ── EXPERIENCE + PROJECTS (order by level) ────────────────────────────
    experience = data.get("experience", [])
    projects   = data.get("projects", [])
    level      = data.get("experience_level", "junior")

    if level == "experienced":
        _render_experience(doc, experience)
        _render_projects(doc, projects)
    else:
        _render_projects(doc, projects)
        _render_experience(doc, experience)

    # ── EDUCATION ─────────────────────────────────────────────────────────
    education = [e for e in data.get("education", []) if e.get("institution")]
    if education:
        _section_header(doc, "Education")
        for edu in education:
            _role_header(doc, [
                (edu.get("institution", ""), True),
                (edu.get("year", ""),        False),
            ])
            degree_text = edu.get("degree", "")
            gpa_text    = f"  ·  GPA: {edu['gpa']}" if edu.get("gpa") else ""
            if degree_text or gpa_text:
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after  = Pt(2)
                r = p.add_run(degree_text + gpa_text)
                r.font.name    = "Calibri"
                r.font.size    = Pt(10.5)
                r.font.italic  = True

    # ── CERTIFICATIONS ────────────────────────────────────────────────────
    certs = [c for c in data.get("certifications", []) if c.get("name")]
    if certs:
        _section_header(doc, "Certifications")
        for cert in certs:
            parts = [cert.get("name", ""), cert.get("issuer", ""), cert.get("year", "")]
            _bullet(doc, "  ·  ".join(p for p in parts if p))

    # ── Save ──────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
