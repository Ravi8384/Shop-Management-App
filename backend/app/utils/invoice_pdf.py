"""Downloadable invoice PDF (ReportLab)."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _money(v) -> str:
    return f"{float(v):,.2f}"


def build_invoice_pdf(shop: dict, invoice: dict, customer_lines: list[str], lines: list[dict],
                      totals: dict, payments: list[dict]) -> bytes:
    styles = getSampleStyleSheet()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36,
                            title=f"Invoice {invoice['invoice_number']}")
    blue = colors.HexColor("#1f4f8f")
    story: list = [
        Paragraph(f"<b>{shop.get('shop_name', '')}</b>", styles["Title"]),
        Paragraph(shop.get("address", "") or "", styles["Normal"]),
        Paragraph(" | ".join(x for x in [
            f"Phone: {shop['phone']}" if shop.get("phone") else "",
            f"GSTIN: {shop['gstin']}" if shop.get("gstin") else "",
        ] if x), styles["Normal"]),
        Spacer(1, 12),
        Paragraph(f"<b>TAX INVOICE</b> &nbsp; No. {invoice['invoice_number']} &nbsp; Date: {invoice['sale_date'][:10]}",
                  styles["Heading3"]),
        Paragraph("<br/>".join(customer_lines), styles["Normal"]),
        Spacer(1, 12),
    ]

    header = ["#", "SKU", "Item", "Qty", "Rate", "Disc", "Taxable", "GST %", "GST", "Amount"]
    rows: list = [header]
    for i, line in enumerate(lines, start=1):
        rows.append([
            str(i), line["sku"], Paragraph(line["name"], styles["Normal"]), line["quantity"],
            _money(line["unit_price"]), _money(line["discount_amount"]), _money(line["taxable_amount"]),
            f"{line['gst_percent']}", _money(line["gst_amount"]), _money(line["line_total"]),
        ])
    table = Table(rows, repeatRows=1, colWidths=[22, 62, 150, 40, 52, 44, 58, 40, 50, 62])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), blue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story += [table, Spacer(1, 12)]

    summary = [
        ["Taxable amount", _money(totals["taxable"])],
        ["GST", _money(totals["gst"])],
        ["Discount", _money(totals["discount"])],
        ["Grand total", _money(totals["grand_total"])],
        ["Paid", _money(totals["paid"])],
        ["Outstanding", _money(totals["outstanding"])],
    ]
    totals_table = Table(summary, colWidths=[120, 90], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 3), (-1, 3), 0.8, colors.black),
        ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
    ]))
    story += [totals_table, Spacer(1, 12)]

    if payments:
        story.append(Paragraph("<b>Payments</b>", styles["Heading4"]))
        for p in payments:
            story.append(Paragraph(f"{p['payment_date']} &nbsp; {p['method']} &nbsp; {p['payment_number']} "
                                   f"&nbsp; {_money(p['amount'])}", styles["Normal"]))
        story.append(Spacer(1, 12))

    story.append(Paragraph(shop.get("terms_and_conditions", "") or "", styles["Italic"]))
    story.append(Paragraph(shop.get("invoice_footer", "") or "", styles["Normal"]))
    doc.build(story)
    return buffer.getvalue()
