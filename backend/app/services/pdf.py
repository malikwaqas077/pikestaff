"""Quote PDFs (QTE-04): an internal view with the full costing, and a customer view
that hides internal costs and margin. ReportLab, so it packs into the executable.
"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..engine.models import QuoteResult, QuoteSpec, RuleSet
from ..seedload import SEED_DIR

# Pike Textiles brand colours, from the logo.
INK = colors.HexColor("#0e4a5c")
ACCENT = colors.HexColor("#12627a")
MUTED = colors.HexColor("#5b6b70")
LINE = colors.HexColor("#c9dde0")
LOGO = SEED_DIR / "brand" / "pike-logo.png"

CATEGORY_LABEL = {
    "materials": "Materials", "labour": "Labour", "machine": "Machine time", "setup": "Setup",
    "adjustments": "Adjustments", "margin": "Margin", "shipping": "Shipping",
}


def _gbp(v: Any) -> str:
    return f"£{Decimal(str(v)):,.2f}"


def render(number: str, status: str, spec: QuoteSpec, result: QuoteResult, rules: RuleSet, view: str = "internal") -> bytes:
    if result.totals is None:
        raise ValueError("a blocked quote has no PDF")
    t = result.totals
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Quote {number}", author="Pikestaff, Pike Textiles quote builder (prototype)")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=INK, fontSize=18, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=INK, fontSize=11.5, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=MUTED, leading=10)
    right = ParagraphStyle("r", parent=body, alignment=TA_RIGHT)

    def label(field: str, key: str) -> str:
        o = rules.option(field, key)
        return o.label if o else key

    story: list[Any] = []
    if LOGO.exists():
        logo = Image(str(LOGO), width=32 * mm, height=32 * mm * 142 / 200)
        logo.hAlign = "LEFT"
        story.append(logo)
        story.append(Spacer(1, 4))
    else:
        story.append(Paragraph("Pike Textiles", ParagraphStyle("brand", parent=body, textColor=ACCENT, fontSize=10, fontName="Helvetica-Bold")))
    title = "Quotation" if view == "customer" else "Quotation: internal costing"
    story.append(Paragraph(f"{title} {number}", h1))
    story.append(Paragraph(
        f"Prepared {result.as_of:%d %B %Y} · valid until {result.validity_date:%d %B %Y} · status: {status}"
        + ("" if view == "customer" else f" · rule set v{result.rules_version}, rate set v{result.rates_version}"), small))
    story.append(Spacer(1, 6))

    info = [
        ["Customer", spec.customer_name, "Reference", spec.customer_reference or "-"],
        ["Books", f"{spec.books} x {label('book_type', spec.book_type)}", "Date required", f"{spec.date_required:%d %b %Y}"],
        ["Size", label("book_size", spec.book_size), "Swatch", f"{label('swatch_size', spec.swatch_size)}, {label('edge_finish', spec.edge_finish).lower()}"],
        ["Cover", label("cover", spec.cover), "Binding", label("binding", spec.binding)],
        ["Graphics", label("cover_graphics", spec.cover_graphics), "Eco build", "Yes (PVC-free, glue-free)" if spec.eco_build else "No"],
        ["Swatches", f"{result.derived['distinct_swatches']} per set, {result.derived['volumes']} volume(s), {result.derived['pages_per_book']} pages",
         "Delivery", label("shipping", spec.shipping)],
    ]
    ti = Table([[Paragraph(f"<b>{a}</b>", body), Paragraph(str(b), body), Paragraph(f"<b>{c}</b>", body), Paragraph(str(d), body)] for a, b, c, d in info],
               colWidths=[24 * mm, 63 * mm, 26 * mm, 61 * mm])
    ti.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story.append(ti)

    story.append(Paragraph("Fabrics", h2))
    frows = [["Fabric", "Use", "Weight", "Supply", "Colourways"]]
    for f in spec.fabrics:
        frows.append([Paragraph(f.name, body), f.usage, f"{f.weight_gsm} gsm", "Customer" if f.supply == "customer" else "Pike",
                      Paragraph(", ".join(f.colourways), small)])
    tf = Table(frows, colWidths=[38 * mm, 20 * mm, 20 * mm, 18 * mm, 78 * mm], repeatRows=1)
    tf.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONTSIZE", (0, 1), (-1, -1), 8.5),
                            ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(tf)

    if view == "internal":
        story.append(Paragraph("Costing", h2))
        rows: list[list[Any]] = [["Line", "Qty", "Unit cost", "Total", "Source"]]
        for cat in ("materials", "labour", "machine", "setup", "adjustments", "margin", "shipping"):
            lines = [ln for ln in result.lines if ln.category == cat]
            if not lines:
                continue
            rows.append([Paragraph(f"<b>{CATEGORY_LABEL[cat]}</b>", body), "", "", Paragraph(f"<b>{_gbp(sum(ln.total for ln in lines))}</b>", right), ""])
            for ln in lines:
                src = ", ".join(f"{s.id}{' v' + str(s.version) if s.version else ''}" for s in ln.sources if s.kind in ("rate", "rule", "stage", "band"))
                desc = ln.description + (f" <font color='#8a5a2b'>[override: {ln.override_reason}; was {_gbp(ln.original_total)}]</font>" if ln.overridden else "")
                rows.append([Paragraph(desc, small), f"{ln.quantity.normalize():f} {ln.unit}", _gbp(ln.unit_cost) if ln.unit not in ("%", "% of labour") else "",
                             Paragraph(_gbp(ln.total), right), Paragraph(src, small)])
        tc = Table(rows, colWidths=[72 * mm, 24 * mm, 18 * mm, 22 * mm, 38 * mm], repeatRows=1)
        tc.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONTSIZE", (0, 1), (-1, -1), 7.5),
                                ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(tc)
        totals = [
            ["Base cost", _gbp(t.base_cost)], [f"Margin ({t.margin_pct}%)", _gbp(t.margin)], ["Shipping", _gbp(t.shipping)],
            ["Total ex VAT", _gbp(t.subtotal_ex_vat)], [f"VAT ({t.vat_pct}%)", _gbp(t.vat)], ["Total inc VAT", _gbp(t.total_inc_vat)],
            ["Price per book (ex VAT)", _gbp(t.price_per_book)],
        ]
        fired = [f"{f.rule_id} v{f.version}: {f.message}" for f in result.rules_applied]
        if fired:
            story.append(Paragraph("Rules applied", h2))
            for m in fired:
                story.append(Paragraph(m, small))
    else:
        story.append(Paragraph("Price", h2))
        totals = [
            [f"{spec.books} sample books ({result.derived['distinct_swatches']} swatches each)", _gbp(t.subtotal_ex_vat - t.shipping)],
            ["Delivery", _gbp(t.shipping)],
            ["Total ex VAT", _gbp(t.subtotal_ex_vat)], [f"VAT ({t.vat_pct}%)", _gbp(t.vat)], ["Total inc VAT", _gbp(t.total_inc_vat)],
            ["Price per book (ex VAT)", _gbp(t.price_per_book)],
        ]
    story.append(Spacer(1, 6))
    tt = Table([[Paragraph(a, body), Paragraph(f"<b>{b}</b>" if "Total inc" in a else b, right)] for a, b in totals], colWidths=[120 * mm, 54 * mm])
    tt.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.6, INK), ("LINEBELOW", (0, -2), (-1, -2), 0.6, INK),
                            ("BACKGROUND", (0, -2), (-1, -2), colors.HexColor("#e6f0f1"))]))
    story.append(tt)
    if result.lead_time:
        story.append(Spacer(1, 6))
        story.append(Paragraph(f"Estimated lead time: {result.lead_time.lead_time_days} working days from order.", body))
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "Prototype output for the University of Suffolk and Pike Textiles KTP technical task. The Pike Textiles name and logo belong "
        "to Pike Textiles and are used only for this prototype. All costs are estimates and all "
        "customer data is synthetic. Not a real offer.", small))
    doc.build(story)
    return buf.getvalue()
