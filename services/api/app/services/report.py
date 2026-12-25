"""
The compliance report: one analysis run and its review, as a PDF a person can
hand in.

It says, in this order: what was reviewed and how the review ended, what was
checked and what was not, where the findings sit on the plan, each finding with
what it rests on and what the reviewer decided, and what the run was given.
A report taken before the review is complete is marked as a draft on every page.
"""
import gzip
import io
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    CondPageBreak, Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from sqlalchemy.orm import Session

from app.core import i18n
from app.core.i18n import tr
from app.models import AnalysisRun, File, Finding, FindingFeedback, Organization, Project, Submission, User
from app.services import review

logger = logging.getLogger(__name__)


def _register_fonts():
    """
    Use DejaVu Sans when the image has it: the built-in Helvetica cannot draw
    Romanian diacritics (s/t with comma below), which would print as boxes.
    """
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    base = '/usr/share/fonts/truetype/dejavu'
    try:
        pdfmetrics.registerFont(TTFont('DejaVuSans', f'{base}/DejaVuSans.ttf'))
        pdfmetrics.registerFont(TTFont('DejaVuSans-Bold', f'{base}/DejaVuSans-Bold.ttf'))
        pdfmetrics.registerFontFamily(
            'DejaVuSans', normal='DejaVuSans', bold='DejaVuSans-Bold',
            italic='DejaVuSans', boldItalic='DejaVuSans-Bold',
        )
        return 'DejaVuSans', 'DejaVuSans-Bold'
    except Exception:
        return 'Helvetica', 'Helvetica-Bold'


FONT, FONT_BOLD = _register_fonts()

SEVERITY_ORDER = ['critical', 'high', 'medium', 'warning', 'low', 'info']
MARGIN = 18 * mm

INK = colors.HexColor('#1f2937')
MUTED = colors.HexColor('#6b7280')
LINE = colors.HexColor('#d1d5db')
SHADE = colors.HexColor('#f3f4f6')
ACCENT = colors.HexColor('#c2410c')
GOOD = colors.HexColor('#15803d')
CAUTION = colors.HexColor('#b45309')
SEVERITY_COLOUR = {
    'critical': colors.HexColor('#b91c1c'), 'high': colors.HexColor('#b91c1c'),
    'medium': CAUTION, 'warning': CAUTION,
    'low': colors.HexColor('#1d4ed8'), 'info': colors.HexColor('#1d4ed8'),
}

# What a reviewer did with a finding, in the report's words
DECISION = {
    'accepted': "Confirmed", 'modified': "Confirmed", 'rejected': "Dismissed",
    'needs_info': "Waiting for information", 'pending': "Not decided",
}
DECISION_COLOUR = {'accepted': GOOD, 'modified': GOOD, 'rejected': MUTED, 'needs_info': CAUTION, 'pending': CAUTION}

_MONTHS_RO = ("ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august",
              "septembrie", "octombrie", "noiembrie", "decembrie")


def _date(moment: datetime, with_time: bool = False) -> str:
    """December 24, 2026 / 24 decembrie 2026, optionally with the time in UTC."""
    if i18n.current() == "ro":
        day = f"{moment.day} {_MONTHS_RO[moment.month - 1]} {moment.year}"
        return f"{day}, {moment:%H:%M} UTC" if with_time else day
    return moment.strftime("%B %d, %Y at %H:%M UTC" if with_time else "%B %d, %Y")


def _label(value: str) -> str:
    """A severity, status or check name from the database, for the reader: 'fire_safety' → 'Fire safety'."""
    words = str(value or "").replace("_", " ").strip()
    return tr(words[:1].upper() + words[1:].lower()) if words else ""


def _value(enum_or_str) -> str:
    """Enum columns come back as enum members; reports want the plain value."""
    return getattr(enum_or_str, 'value', enum_or_str) or ''


def _text(value) -> str:
    """Escape free text for reportlab Paragraph markup (it parses XML-like tags)."""
    return escape(str(value)).replace("\n", "<br/>") if value is not None else ''


def _hex(colour) -> str:
    return '#' + colour.hexval()[2:]


def _evidence(finding: Finding, key: str, default: str = '') -> str:
    """Title, description, location and recommendation live in the evidence JSON."""
    value = (finding.evidence or {}).get(key)
    return value if value else default


def _title(finding: Finding) -> str:
    return _evidence(finding, 'title') or (finding.statement or '')[:120]


def _size(size_bytes: Optional[int]) -> str:
    size = float(size_bytes or 0)
    return f"{size / 1024:.0f} KB" if size < 1024 * 1024 else f"{size / (1024 * 1024):.1f} MB"


_SVG_CLASS = re.compile(r'\.(C\d+)\s*\{([^}]*)\}')


def _inline_styles(svg: str) -> str:
    """
    The plan's SVG keeps its colours in a style sheet, which the PDF library
    does not read: every shape would come out solid black. Write each shape's
    colours on the shape itself.
    """
    attributes = {}
    for name, body in _SVG_CLASS.findall(svg[:svg.find('</def>') + 1 or 200_000]):
        pairs = (part.split(':', 1) for part in body.split(';') if ':' in part)
        attributes[name] = ' '.join(
            f'{key.strip()}="{value.strip()}"' for key, value in pairs
            if not (key.strip() == 'stroke-width' and value.strip() == 'none'))
    return re.sub(r'class="(C\d+)"', lambda m: attributes.get(m.group(1), m.group(0)), svg) if attributes else svg


class _Styles:
    def __init__(self):
        base = getSampleStyleSheet()['Normal']

        def style(name, **more):
            more.setdefault('fontName', FONT)
            more.setdefault('textColor', INK)
            return ParagraphStyle(name, parent=base, **more)

        self.title = style('title', fontName=FONT_BOLD, fontSize=20, leading=25, spaceAfter=2)
        self.subtitle = style('subtitle', fontSize=10.5, leading=14, textColor=MUTED, spaceAfter=10)
        self.section = style('section', fontName=FONT_BOLD, fontSize=13, leading=17, spaceBefore=16, spaceAfter=7,
                             textColor=ACCENT)
        self.group = style('group', fontName=FONT_BOLD, fontSize=10.5, leading=14, spaceBefore=10, spaceAfter=5)
        self.body = style('body', fontSize=9.5, leading=13.5, spaceAfter=4)
        self.small = style('small', fontSize=8.5, leading=11.5, textColor=MUTED)
        self.cell = style('cell', fontSize=9, leading=12)
        self.head = style('head', fontName=FONT_BOLD, fontSize=8.5, leading=11, textColor=MUTED)
        self.finding = style('finding', fontName=FONT_BOLD, fontSize=10.5, leading=14)
        self.stamp = style('stamp', fontName=FONT_BOLD, fontSize=13, leading=17)
        self.centre = style('centre', fontSize=8.5, leading=11, alignment=TA_CENTER, textColor=MUTED)


class _Pages(pdf_canvas.Canvas):
    """A canvas that knows how many pages there are, so each can say 'Page 2 of 7'."""

    def __init__(self, *args, footer: str = '', draft: str = '', **kwargs):
        super().__init__(*args, **kwargs)
        self._saved: List[dict] = []
        self._footer, self._draft = footer, draft

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._furniture(total)
            super().showPage()
        super().save()

    def _furniture(self, total: int):
        width, height = self._pagesize
        self.saveState()
        self.setStrokeColor(LINE)
        self.setLineWidth(0.5)
        self.line(MARGIN, 13 * mm, width - MARGIN, 13 * mm)
        self.setFont(FONT, 7.5)
        self.setFillColor(MUTED)
        self.drawString(MARGIN, 9 * mm, self._footer)
        self.drawRightString(width - MARGIN, 9 * mm, tr("Page {number} of {total}", number=self._pageNumber, total=total))
        if self._draft:
            self.setFont(FONT_BOLD, 8)
            self.setFillColor(CAUTION)
            self.drawRightString(width - MARGIN, height - 11 * mm, self._draft)
        self.restoreState()


class _Plan(Flowable):
    """A drawing with a numbered pin on each finding that has a place on it."""

    def __init__(self, png: bytes, pixels: Tuple[int, int], pins: List[Tuple[int, float, float, Any]],
                 max_width: float, max_height: float):
        super().__init__()
        scale = min(max_width / pixels[0], max_height / pixels[1])
        self.width, self.height = pixels[0] * scale, pixels[1] * scale
        self._png, self._pins = png, pins

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        from reportlab.lib.utils import ImageReader
        c = self.canv
        c.drawImage(ImageReader(io.BytesIO(self._png)), 0, 0, self.width, self.height)
        c.setStrokeColor(LINE)
        c.setLineWidth(0.5)
        c.rect(0, 0, self.width, self.height)
        radius = 6.5
        for number, u, v, colour in self._pins:
            x, y = u * self.width, (1 - v) * self.height
            c.setFillColor(colour)
            c.setStrokeColor(colors.white)
            c.setLineWidth(1)
            c.circle(x, y, radius, stroke=1, fill=1)
            c.setFillColor(colors.white)
            c.setFont(FONT_BOLD, 7 if number < 10 else 6)
            c.drawCentredString(x, y - 2.4, str(number))


class _SignatureLine(Flowable):
    def __init__(self, width: float):
        super().__init__()
        self.width, self.height = width, 16 * mm

    def draw(self):
        self.canv.setStrokeColor(INK)
        self.canv.setLineWidth(0.6)
        self.canv.line(0, 2, self.width, 2)


class ReportService:
    """Builds the PDF report of an analysis run."""

    def __init__(self, db: Session):
        self.db = db

    def generate_compliance_report(
        self,
        analysis_run_id: UUID,
        org_id: UUID,
        options: Optional[Dict[str, Any]] = None
    ) -> bytes:
        """
        The report of one analysis run, as PDF bytes.

        options:
            - page_size: 'a4' (default) or 'letter'
            - finding_statuses, severity_levels: only these findings (default: all)
            - include_summary, include_statistics: the summary table (default: True)
            - include_metadata: what was checked and what the run was given (default: True)
            - include_findings: the findings themselves (default: True)
            - include_recommendations: each finding's recommendation (default: True)
            - include_plan: the drawing with the findings marked on it (default: True)
        """
        # The report is in the language its findings were written in
        analysis_run = self._get_analysis_run(analysis_run_id, org_id)
        with i18n.use(i18n.of_run(analysis_run.config)):
            return self._build(analysis_run, options or {})

    # --- reading -----------------------------------------------------------------

    def _get_analysis_run(self, analysis_run_id: UUID, org_id: UUID) -> AnalysisRun:
        """The run, if it belongs to the organization."""
        analysis_run = self.db.query(AnalysisRun).filter(AnalysisRun.id == analysis_run_id).first()
        if not analysis_run:
            raise ValueError("Analysis run not found")
        submission = self.db.query(Submission).filter(Submission.id == analysis_run.submission_id).first()
        project = self.db.query(Project).filter(Project.id == submission.project_id).first() if submission else None
        if not submission or not project or project.org_id != org_id:
            raise ValueError("Access denied")
        return analysis_run

    def _get_filtered_findings(self, analysis_run_id: UUID, statuses: Optional[List[str]] = None,
                               severities: Optional[List[str]] = None) -> List[Finding]:
        """The run's findings, most severe first, in a stable order."""
        query = self.db.query(Finding).filter(Finding.analysis_run_id == analysis_run_id)
        if statuses:
            query = query.filter(Finding.status.in_(statuses))
        if severities:
            query = query.filter(Finding.severity.in_(severities))
        rank = {severity: place for place, severity in enumerate(SEVERITY_ORDER)}
        return sorted(query.order_by(Finding.created_at, Finding.id).all(),
                      key=lambda f: rank.get(_value(f.severity).lower(), len(rank)))

    def _history(self, findings: List[Finding]) -> Dict[Any, List[Tuple[FindingFeedback, Optional[User]]]]:
        """What was decided and said about each finding, oldest first."""
        out: Dict[Any, List[Tuple[FindingFeedback, Optional[User]]]] = {}
        ids = [f.id for f in findings]
        if not ids:
            return out
        rows = self.db.query(FindingFeedback, User).outerjoin(User, User.id == FindingFeedback.reviewer_id).filter(
            FindingFeedback.finding_id.in_(ids)).order_by(FindingFeedback.created_at).all()
        for entry, person in rows:
            out.setdefault(entry.finding_id, []).append((entry, person))
        return out

    # --- the document ------------------------------------------------------------

    def _build(self, run: AnalysisRun, options: Dict[str, Any]) -> bytes:
        submission = run.submission
        project = submission.project
        organization = project.organization
        findings = self._get_filtered_findings(run.id, statuses=options.get('finding_statuses'),
                                               severities=options.get('severity_levels'))
        state = review.state(self.db, run)
        history = self._history(findings)
        numbers = {f.id: n for n, f in enumerate(findings, 1)}
        styles = _Styles()

        page_size = letter if options.get('page_size') == 'letter' else A4
        width = page_size[0] - 2 * MARGIN
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=page_size, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=20 * mm,
            title=tr("Compliance Report - {name}", name=submission.name), author=organization.name,
        )

        story: List[Any] = []
        story += self._head(organization, project, submission, run, styles, width)
        story += self._outcome(state, styles, width)
        if options.get('include_summary', True) and options.get('include_statistics', True):
            story += self._summary(findings, styles, width)
        if options.get('include_metadata', True):
            story += self._checked(run, styles, width)
        if options.get('include_metadata', True):
            story += self._since(run, numbers, styles, width)
        if options.get('include_plan', True) and findings:
            story += self._plans(run, submission, findings, numbers, styles, width, page_size[1])
        if options.get('include_findings', True):
            story += self._findings(findings, history, numbers, styles, width,
                                    recommendations=options.get('include_recommendations', True))
        if options.get('include_metadata', True):
            story += self._given(run, submission, styles, width)
        story += self._limits(styles)
        story += self._signature(state, submission, styles, width)

        footer = f"{organization.name}  ·  {project.name}  ·  {submission.name}"
        draft = '' if state["complete"] else tr("DRAFT: the review is not complete")
        doc.build(story, canvasmaker=lambda *a, **k: _Pages(*a, footer=footer[:110], draft=draft, **k))
        return buffer.getvalue()

    def _table(self, rows: List[List[Any]], widths: List[float], header: bool = True, extra: Optional[List] = None) -> Table:
        table = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
        commands = [
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('LINEBELOW', (0, 0), (-1, -1), 0.4, LINE),
        ]
        if header:
            commands += [('BACKGROUND', (0, 0), (-1, 0), SHADE), ('LINEABOVE', (0, 0), (-1, 0), 0.4, LINE)]
        table.setStyle(TableStyle(commands + (extra or [])))
        return table

    def _head(self, organization: Organization, project: Project, submission: Submission, run: AnalysisRun,
              s: _Styles, width: float) -> List:
        started_by = (run.config or {}).get("started_by")
        rows = [
            [tr("Organization:"), organization.name],
            [tr("Project:"), project.name],
            [tr("Submission:"), submission.name],
            [tr("Analysis Date:"), _date(run.finished_at or run.created_at, with_time=True)
             + (f"  ·  {started_by}" if started_by else "")],
            [tr("Report Generated:"), _date(datetime.now(timezone.utc), with_time=True)],
        ]
        table = Table([[Paragraph(_text(k), s.head), Paragraph(_text(v), s.cell)] for k, v in rows],
                      colWidths=[38 * mm, width - 38 * mm])
        table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 2.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5), ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ]))
        return [
            Paragraph(tr("Building Compliance Report"), s.title),
            Paragraph(_text(f"{project.name}  ·  {submission.name}"), s.subtitle),
            table, Spacer(1, 10),
        ]

    def _outcome(self, state: Dict[str, Any], s: _Styles, width: float) -> List:
        """How the review ended, or how far it is: the first thing a reader looks for."""
        counts = tr("{accepted} confirmed · {rejected} dismissed · {needs_info} waiting for information · {pending} not decided",
                    accepted=state["accepted"], rejected=state["rejected"], needs_info=state["needs_info"],
                    pending=state["pending"])
        if state["complete"]:
            approved = state["outcome"] == "approved"
            colour = GOOD if approved else CAUTION
            headline = tr("Review outcome: approved") if approved else tr("Review outcome: changes needed")
            when = datetime.fromisoformat(state["at"]) if state.get("at") else None
            lines = [Paragraph(f'<font color="{_hex(colour)}">{headline}</font>', s.stamp),
                     Paragraph(_text(tr("Reviewed by {name} on {date}", name=state.get("by") or "?",
                                        date=_date(when) if when else "?")), s.body)]
            if state.get("note"):
                lines.append(Paragraph(_text(state["note"]), s.body))
        else:
            colour = CAUTION
            headline = tr("Review not complete")
            lines = [Paragraph(f'<font color="{_hex(colour)}">{headline}</font>', s.stamp),
                     Paragraph(tr("This report is a draft: a reviewer has not yet completed the review of this analysis."),
                               s.body)]
        if state["total"]:
            lines.append(Paragraph(_text(counts), s.small))
        box = Table([[lines]], colWidths=[width])
        box.setStyle(TableStyle([
            ('BOX', (0, 0), (-1, -1), 0.8, colour), ('LINEBEFORE', (0, 0), (0, -1), 4, colour),
            ('LEFTPADDING', (0, 0), (-1, -1), 12), ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        return [box]

    def _summary(self, findings: List[Finding], s: _Styles, width: float) -> List:
        story = [Paragraph(tr("Executive Summary"), s.section)]
        if not findings:
            return story + [Paragraph(tr("The analysis reported no findings."), s.body)]
        columns = ['accepted', 'rejected', 'needs_info', 'pending']
        rows = [[Paragraph(tr("Severity"), s.head), Paragraph(tr("Findings"), s.head)]
                + [Paragraph(tr(DECISION[c]), s.head) for c in columns]]
        totals = [0] * (len(columns) + 1)
        for severity in SEVERITY_ORDER:
            own = [f for f in findings if _value(f.severity).lower() == severity]
            if not own:
                continue
            by = [sum(1 for f in own if (_value(f.status) == c or (c == 'accepted' and _value(f.status) == 'modified')))
                  for c in columns]
            for place, n in enumerate([len(own)] + by):
                totals[place] += n
            rows.append([Paragraph(f'<font color="{_hex(SEVERITY_COLOUR[severity])}"><b>{_label(severity)}</b></font>', s.cell)]
                        + [Paragraph(str(n), s.cell) for n in [len(own)] + by])
        rows.append([Paragraph(f"<b>{tr('Total')}</b>", s.cell)] + [Paragraph(f"<b>{n}</b>", s.cell) for n in totals])
        first = 34 * mm
        rest = (width - first) / 5
        return story + [self._table(rows, [first] + [rest] * 5)]

    def _checked(self, run: AnalysisRun, s: _Styles, width: float) -> List:
        """Each check the run was asked for: whether it was made, how, and what it could not judge."""
        coverage = (run.config or {}).get("coverage") or {}
        if not coverage:
            return []
        language = i18n.current()
        method = {"rules": tr("Fixed rules"), "rules_and_model": tr("Fixed rules, then a language model"),
                  "model_grounded": tr("A language model, on the regulation's text")}
        rows = [[Paragraph(tr("Check"), s.head), Paragraph(tr("Result"), s.head), Paragraph(tr("Findings"), s.head)]]
        gaps: List[str] = []
        for check, record in coverage.items():
            record = record or {}
            if record.get("status") == "assessed":
                how = method.get(record.get("method"), "")
                books = ", ".join(f"{b.get('id')} {b.get('version')}" for b in record.get("rulebooks") or [] if isinstance(b, dict))
                sources = ", ".join(str(x) for x in (record.get("sources") or [])[:4])
                detail = "<br/>".join(_text(x) for x in (how, books, sources) if x)
                result = f'<font color="{_hex(GOOD)}"><b>{tr("Checked")}</b></font>' + (f"<br/>{detail}" if detail else "")
                gap = (record.get("model_pass") or {}).get("reason")
                if gap:
                    result += f"<br/><i>{_text(i18n.said_in(language, gap))}</i>"
            else:
                reason = i18n.said_in(language, record.get("reason") or "")
                result = f'<font color="{_hex(CAUTION)}"><b>{tr("Not checked")}</b></font>' + (f"<br/>{_text(reason)}" if reason else "")
            rows.append([Paragraph(_text(_label(check)), s.cell), Paragraph(result, s.cell),
                         Paragraph(str(record.get("findings") or 0), s.cell)])
            for item in record.get("not_assessed") or []:
                if isinstance(item, dict) and item.get("topic"):
                    gaps.append(f"<b>{_text(item['topic'])}</b>: {_text(item.get('reason') or '')}")
        story = [CondPageBreak(45 * mm), Paragraph(tr("What was checked"), s.section),
                 self._table(rows, [42 * mm, width - 42 * mm - 22 * mm, 22 * mm])]
        if gaps:
            story.append(Paragraph(tr("Could not be judged from the drawings"), s.group))
            story += [Paragraph(f"&bull; {gap}", s.body) for gap in gaps]
        return story

    def _since(self, run: AnalysisRun, numbers: Dict[Any, int], s: _Styles, width: float) -> List:
        """For a revision: what it did to the findings of the review before it."""
        try:
            from app.services import revision
            result = revision.report(self.db, run)
        except Exception as e:
            logger.warning("The report of run %s is made without the comparison with the earlier review: %s", run.id, e)
            return []
        if not result:
            return []
        base = result["baseline"]
        when = _date(datetime.fromisoformat(base["at"])) if base.get("at") else "?"
        lead = (tr("The review completed on {date} by {name} asked for changes. This analysis is of the revised drawings.",
                   date=when, name=base.get("by") or "?")
                if base.get("outcome") == "changes_requested" else
                tr("The review completed on {date} by {name} approved the submission. This analysis was run afterwards.",
                   date=when, name=base.get("by") or "?"))
        story: List[Any] = [CondPageBreak(45 * mm), Paragraph(tr("Since the previous review"), s.section),
                            Paragraph(_text(lead), s.body)]
        change = {"unchanged": tr("Unchanged"), "revised": tr("Revised"), "added": tr("Added"), "removed": tr("Removed")}
        rows = [[Paragraph(tr("Drawing"), s.head), Paragraph(tr("Result"), s.head)]]
        for f in result["files"]:
            said = tr("Revised, replaces {name}", name=f["was"]) if f["change"] == "revised" and f.get("was") else change[f["change"]]
            rows.append([Paragraph(_text(f["name"]), s.cell), Paragraph(_text(said), s.cell)])
        if len(rows) > 1:
            story += [self._table(rows, [width * 0.6, width * 0.4]), Spacer(1, 4)]

        def listed(heading: str, items: List[Dict[str, Any]], numbered: bool) -> List:
            if not items:
                return []
            lines = []
            for item in items:
                number = numbers.get(UUID(item["id"])) if numbered else None
                tail = ""
                if "drawing_changed" in item:
                    tail = " (" + (tr("on a drawing that was revised") if item["drawing_changed"]
                                   else tr("on a drawing that has not changed")) + ")"
                lines.append(f"&bull; {f'<b>{number}.</b> ' if number else ''}{_text(item['title'])}"
                             f"{' · ' + _text(item['drawing']) if item.get('drawing') else ''}{tail}")
            return [Paragraph(heading, s.group)] + [Paragraph(line, s.body) for line in lines]

        story += listed(tr("Resolved: no longer reported ({count})", count=len(result["resolved"])), result["resolved"], False)
        story += listed(tr("Still open: confirmed before and reported again ({count})", count=len(result["still_open"])),
                        result["still_open"], True)
        story += listed(tr("New in this revision ({count})", count=len(result["new"])), result["new"], True)
        return story

    def _plans(self, run: AnalysisRun, submission: Submission, findings: List[Finding], numbers: Dict[Any, int],
               s: _Styles, width: float, page_height: float) -> List:
        """The drawings with the findings marked on them. Left out, quietly, when a plan cannot be drawn."""
        try:
            import fitz
            from app.grounding import dxf_view
            from app.services.drawing_view import DrawingViews, pick_drawings, pins_for
        except Exception:        # a server without the drawing tools still makes a report
            return []
        story: List[Any] = []
        try:
            files = self.db.query(File).filter(File.submission_id == submission.id,
                                               File.is_deleted == False).order_by(File.created_at).all()  # noqa: E712
            known = [dxf_view.drawing_name(f.filename) for f in files]
            views = DrawingViews()
            by_id = {str(f.id): f for f in findings}
            for file in pick_drawings(files)[:3]:
                meta = views.meta(file)
                pins = pins_for(findings, file.filename, known, meta["index"]) if meta else []
                image = views.image(file) if pins else None
                if not image:
                    continue
                drawing = fitz.open(stream=_inline_styles(gzip.decompress(image).decode("utf-8")).encode("utf-8"), filetype="svg")   # kept: a page dies with its document
                page = drawing[0]
                zoom = 1700 / max(page.rect.width, 1)
                pixmap = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                marks = []
                for pin in pins:
                    finding = by_id.get(pin["finding_id"])
                    if finding is None:
                        continue
                    colour = SEVERITY_COLOUR.get(_value(finding.severity).lower(), MUTED)
                    marks += [(numbers[finding.id], u, v, colour) for u, v in pin["points"][:6]]
                if not marks:
                    continue
                story.append(KeepTogether([
                    Paragraph(_text(file.filename), s.group),
                    _Plan(pixmap.tobytes("png"), (pixmap.width, pixmap.height), marks, width, page_height * 0.52),
                    Spacer(1, 3),
                    Paragraph(tr("The numbers are those of the findings below."), s.small),
                ]))
        except Exception as e:
            logger.warning("The report of run %s is made without the plan: %s", run.id, e)
            return []
        if not story:
            return []
        first = story[0]._content        # the section's heading stays with its first plan
        return [KeepTogether([Paragraph(tr("Findings on the plan"), s.section)] + first)] + story[1:]

    def _finding(self, finding: Finding, entries: List[Tuple[FindingFeedback, Optional[User]]], number: int,
                 s: _Styles, width: float, recommendations: bool) -> Table:
        evidence = finding.evidence or {}
        severity = _value(finding.severity).lower()
        status = _value(finding.status) or 'pending'
        colour = SEVERITY_COLOUR.get(severity, MUTED)
        rule = evidence.get("rule") if isinstance(evidence.get("rule"), dict) else {}

        tags = [f'<font color="{_hex(colour)}"><b>{_label(severity)}</b></font>', _text(_label(finding.category or 'general'))]
        if rule.get("id"):
            tags.append(_text(tr("Rule {id}, version {version}", id=rule["id"], version=rule.get("version", 1))))
        location = _evidence(finding, 'location')
        if location:
            tags.append(_text(location))
        parts: List[Any] = [
            Paragraph(f"{number}. {_text(_title(finding))}", s.finding),
            Paragraph("  ·  ".join(tags), s.small), Spacer(1, 3),
            Paragraph(_text(_evidence(finding, 'description', finding.statement)), s.body),
        ]

        facts = [f for f in evidence.get('facts') or [] if isinstance(f, dict) and f.get('text')]
        if facts:
            parts.append(Paragraph(f"<b>{tr('On the drawing:')}</b><br/>"
                                   + "<br/>".join(f"&bull; {_text(f['text'])}" for f in facts), s.body))

        # What the finding rests on: a clause the rule quotes, or the words the model quoted
        citation = rule.get("citation") if isinstance(rule.get("citation"), dict) else None
        quoted = evidence.get('citation') if isinstance(evidence.get('citation'), dict) else None
        if citation and citation.get("quote"):
            source = " ".join(x for x in (self._regulation_of(rule), str(citation.get("clause") or "")) if x)
            parts.append(Paragraph(f"<b>{tr('Regulation:')}</b> {_text(source)}<br/>"
                                   f"<i>{tr('&ldquo;{quote}&rdquo;', quote=_text(citation['quote']))}</i>", s.body))
        elif quoted and quoted.get('quote'):
            parts.append(Paragraph(f"<b>{tr('Regulation:')}</b> {_text(quoted.get('source') or '')}<br/>"
                                   f"<i>{tr('&ldquo;{quote}&rdquo;', quote=_text(quoted['quote']))}</i>", s.body))
        elif rule.get("basis") == "practice":
            parts.append(Paragraph(f"<i>{tr('A house rule of the rule library: it does not rest on a clause of the regulation.')}</i>",
                                   s.small))

        recommendation = _evidence(finding, 'recommendation')
        if recommendations and recommendation and status != 'rejected':
            parts.append(Paragraph(f"<b>{tr('Recommendation:')}</b> {_text(recommendation)}", s.body))

        # The reviewer's decision, then what was said
        decisions = [(e, p) for e, p in entries if _value(e.action) != 'comment']
        decision = f'<font color="{_hex(DECISION_COLOUR.get(status, MUTED))}"><b>{tr(DECISION.get(status, "Not decided"))}</b></font>'
        if decisions and status != 'pending':
            entry, person = decisions[-1]
            decision += " " + _text(tr("by {name} on {date}", name=(person.name or person.email) if person else "?",
                                       date=_date(entry.created_at)))
            if entry.notes:
                decision += f"<br/>{_text(entry.notes)}"
            if entry.final_statement:
                decision += f"<br/><i>{_text(entry.final_statement)}</i>"
        parts.append(Paragraph(f"<b>{tr('Reviewer decision:')}</b> {decision}", s.body))
        earlier = evidence.get("earlier") if isinstance(evidence.get("earlier"), dict) else None
        if earlier and not earlier.get("carried") and earlier.get("status") in DECISION:
            said = f"{tr('Earlier review:')} {tr(DECISION[earlier['status']])}"
            if earlier.get("drawing_changed") and earlier["status"] in ("accepted", "modified", "rejected"):
                said += ", " + tr("reported again after the drawing was revised")
            parts.append(Paragraph(_text(said), s.small))
        for entry, person in entries:
            if _value(entry.action) == 'comment' and entry.notes:
                parts.append(Paragraph(
                    f"<b>{_text((person.name or person.email) if person else '?')}</b>, {_date(entry.created_at)}: "
                    f"{_text(entry.notes)}", s.small))

        box = Table([[parts]], colWidths=[width])
        box.setStyle(TableStyle([
            ('LINEBEFORE', (0, 0), (0, -1), 3, colour), ('LINEBELOW', (0, 0), (-1, -1), 0.4, LINE),
            ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        return box

    def _regulation_of(self, rule: Dict[str, Any]) -> str:
        """The regulation a rule's clause belongs to, as its rulebook names it."""
        try:
            from app.rules.library import load_rulebooks
            return str(load_rulebooks()[rule.get("rulebook")].regulation)
        except Exception:
            return ""

    def _findings(self, findings: List[Finding], history: Dict[Any, List], numbers: Dict[Any, int], s: _Styles,
                  width: float, recommendations: bool) -> List:
        story = [CondPageBreak(60 * mm), Paragraph(tr("Detailed Findings"), s.section)]
        if not findings:
            return story + [Paragraph(tr("The analysis reported no findings."), s.body)]
        standing = [f for f in findings if _value(f.status) != 'rejected']
        dismissed = [f for f in findings if _value(f.status) == 'rejected']
        for severity in SEVERITY_ORDER:
            own = [f for f in standing if _value(f.severity).lower() == severity]
            if not own:
                continue
            story.append(Paragraph(tr("{severity} severity findings ({count})", severity=_label(severity), count=len(own)),
                                   s.group))
            for finding in own:
                story += [self._finding(finding, history.get(finding.id, []), numbers[finding.id], s, width, recommendations),
                          Spacer(1, 5)]
        if dismissed:
            story.append(Paragraph(tr("Dismissed by the reviewer ({count})", count=len(dismissed)), s.group))
            story.append(Paragraph(tr("The reviewer judged that these do not apply. They are kept here for the record."), s.small))
            story.append(Spacer(1, 4))
            for finding in dismissed:
                story += [self._finding(finding, history.get(finding.id, []), numbers[finding.id], s, width, recommendations),
                          Spacer(1, 5)]
        return story

    def _given(self, run: AnalysisRun, submission: Submission, s: _Styles, width: float) -> List:
        """What the run was given: the files by their content, the rulebooks and the regulations."""
        inputs = (run.config or {}).get("inputs") or {}
        files = inputs.get("files") or [
            {"name": f.filename, "size_bytes": f.size_bytes, "sha256": ""}
            for f in self.db.query(File).filter(File.submission_id == submission.id,
                                                File.is_deleted == False).order_by(File.created_at).all()  # noqa: E712
        ]
        story: List[Any] = [Paragraph(tr("Submission Details"), s.section)]
        if files:
            rows = [[Paragraph(tr("File Name"), s.head), Paragraph(tr("Size"), s.head), Paragraph(tr("Fingerprint (SHA-256)"), s.head)]]
            for f in files:
                digest = str(f.get("sha256") or "")
                rows.append([Paragraph(_text(f.get("name")), s.cell), Paragraph(_size(f.get("size_bytes")), s.cell),
                             Paragraph(f"{digest[:16]}…" if digest else "", s.cell)])
            story = [KeepTogether(story + [Paragraph(tr("Analyzed Files"), s.group),
                                           self._table(rows, [width - 24 * mm - 44 * mm, 24 * mm, 44 * mm])])]
        books = [b for b in inputs.get("rulebooks") or [] if isinstance(b, dict)]
        regulations = [r for r in inputs.get("regulations") or [] if isinstance(r, dict)]
        if books or regulations:
            rows = [[Paragraph(tr("Rules and regulations used"), s.head), Paragraph(tr("Version"), s.head)]]
            rows += [[Paragraph(_text(self._book_title(b.get("id"))), s.cell), Paragraph(_text(b.get("version")), s.cell)]
                     for b in books]
            rows += [[Paragraph(_text(r.get("title")), s.cell),
                      Paragraph(_text(tr("{count} excerpts", count=r.get("excerpts") or 0)), s.cell)] for r in regulations]
            story += [Spacer(1, 6), self._table(rows, [width - 44 * mm, 44 * mm])]
        return story if files or books or regulations else []

    def _book_title(self, book_id: Any) -> str:
        """'Fire safety, Romania (ro-fire-p118)' when the library still has the book, else its id."""
        try:
            from app.rules.library import load_rulebooks
            return f"{tr(load_rulebooks()[book_id].title)} ({book_id})"
        except Exception:
            return str(book_id or "")

    def _limits(self, s: _Styles) -> List:
        return [KeepTogether([
            Paragraph(tr("What this report is"), s.section),
            Paragraph(tr("CADVisor reads the drawings and compares what it finds with fixed rules and with the text of the "
                         "regulations. It supports the decision of a qualified person; it is not a certified review and "
                         "does not replace one. A check marked as not checked, and anything listed as not judged, was "
                         "not examined at all: the absence of a finding there says nothing about compliance."), s.body),
        ])]

    def _signature(self, state: Dict[str, Any], submission: Submission, s: _Styles, width: float) -> List:
        """A place to sign on paper, with the reviewer's name when the review is complete."""
        name = state.get("by") if state["complete"] else None
        if not name and submission.reviewer_id:
            person = self.db.query(User).filter(User.id == submission.reviewer_id).first()
            name = (person.name or person.email) if person else None
        column = (width - 12 * mm) / 2
        cells = [[_SignatureLine(column), '', _SignatureLine(column)],
                 [Paragraph(_text(f"{tr('Reviewer')}: {name or ''}"), s.small), '', Paragraph(tr("Date and signature"), s.small)]]
        table = Table(cells, colWidths=[column, 12 * mm, column])
        table.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                                   ('TOPPADDING', (0, 0), (-1, -1), 1), ('BOTTOMPADDING', (0, 0), (-1, -1), 1)]))
        return [KeepTogether([Spacer(1, 14), table])]
