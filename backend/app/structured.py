"""Conservative extraction: retain original anchors and never infer missing money.

Money is parsed with Decimal; a value that cannot be read stays None (never 0). Arithmetic checks only
produce warnings: printed values are never "corrected".
"""
import re
from decimal import Decimal, InvalidOperation

AMOUNT = r"[-−]?[\d,]+(?:\.\d+)?"
LABELS = [
    ("subtotal", r"(?:Subtotal|Net taxable value|Taxable value)"),
    ("tax", r"(?:IGST|CGST|SGST|UTGST|GST|VAT|Tax)\b[^:\d\-−]*"),
    ("reported_total", r"(?:Amount due(?: as printed)?|Grand total|Invoice total|Total amount|Total payable)"),
]
ROW = re.compile(r"^(?:(?P<sku>[A-Z]{2,}-\d+)\s+(?P<desc>.+?)\s+)?(?P<hsn>\d{4,8})\s+(?P<qty>\S+)\s*(?P<uom>[A-Z]{2,3})?\s+"
                 r"(?P<rate>[\d,]+\.\d{2})\s+(?P<gst>\d{1,2})%\s+(?P<amount>[\d,]+\.\d{2})$")


def money(value):
    try:
        return Decimal(re.sub(r"[,\s]", "", (value or "").replace("−", "-")))
    except InvalidOperation:
        return None


def structured(pages, did):
    fields, rows, warnings = {}, [], []
    taxes = []

    def field(name, value, page, anchor):
        if name not in fields:
            fields[name] = {"value": value, "evidence": {"document_id": did, "page_number": page, "text": anchor}}
        elif fields[name]["value"] != value:
            warnings.append({"page_number": page, "message": "Conflicting " + name.replace("_", " "), "text": anchor})

    def summary(name, value, page, anchor):
        if name == "tax":
            if all(t["evidence"]["text"] != anchor for t in taxes):
                taxes.append({"value": value, "evidence": {"document_id": did, "page_number": page, "text": anchor}})
        else:
            field(name, value, page, anchor)

    for p in pages:
        n, text = p["page_number"], p["transcription"]
        raw_lines = text.splitlines()
        lines = [line.strip() for line in raw_lines]
        columns = []  # (start offset, role) of the current section headers, one per layout column
        for raw in raw_lines:
            if not raw.strip():
                continue
            for key, label in LABELS:
                m = re.match(rf"^{label}\s*:?\s*(?:INR|USD|₹)?\s*({AMOUNT})$", raw.strip(), re.I)
                if m:
                    summary(key, m[1], n, raw.strip())
            # Two-column layouts put unrelated fields on one physical line; wide gaps are column breaks.
            cells = [(m.start(), m.group().strip()) for m in re.finditer(r"\S+(?: {1,2}\S+)*", raw)]
            headers = [(start, _section(cell)) for start, cell in cells if _section(cell) is not None]
            if headers:
                columns = headers
                continue
            for start, cell in cells:
                role = next((r for off, r in sorted(columns, reverse=True) if start >= off - 4), columns[0][1] if columns else None)
                for key, pattern in [("invoice_number", r"^(?:Invoice(?: no\.?| number)?|Document no\.|Credit note(?: no\.?)?)[: ]+([\w-]+)$"),
                                     ("manufacturer", r"^Manufacturer:\s*(.+)$"),
                                     ("original_invoice", r"^(?:PO / )?Original invoice:\s*([\w-]+)$")]:
                    m = re.match(pattern, cell, re.I)
                    if m:
                        field(key, m[1], n, cell)
                if role == "supplier":
                    m = re.match(r"^(Legal name|GSTIN(?: sample)?):\s*(.+)$", cell, re.I)
                    if m:
                        field("vendor_gstin" if m[1].lower().startswith("gstin") else "vendor_name", m[2], n, cell)
        _paired_blocks(lines, n, summary)
        if p.get("method") != "native" or not p.get("tables"):
            _text_rows(lines, n, did, rows, warnings, scanned=p.get("method") != "native")
        for table in p.get("tables") or []:
            _table_rows(table, n, did, rows, warnings)

    total = sum((Decimal(r["amount"]) for r in rows), Decimal(0)) if rows and all(r["amount"] is not None for r in rows) else None
    subtotal = money(fields.get("subtotal", {}).get("value"))
    if total is not None and subtotal is not None and abs(total - subtotal) > Decimal("0.01"):
        warnings.append({"message": f"Extracted line total {total} differs from reported subtotal {subtotal}",
                         "page_number": fields["subtotal"]["evidence"]["page_number"], "text": fields["subtotal"]["evidence"]["text"]})
    tax_total = sum((money(t["value"]) or Decimal(0) for t in taxes), Decimal(0)) if taxes and all(money(t["value"]) is not None for t in taxes) else None
    reported = money(fields.get("reported_total", {}).get("value"))
    if subtotal is not None and tax_total is not None and reported is not None:
        expected = subtotal + tax_total
        if abs(expected - reported) > Decimal("0.01"):
            warnings.append({"message": f"Printed total {reported} does not equal taxable value {subtotal} plus tax {tax_total} "
                                        f"(= {expected}; difference {reported - expected}). Printed value kept unchanged.",
                             "page_number": fields["reported_total"]["evidence"]["page_number"],
                             "text": fields["reported_total"]["evidence"]["text"]})
    if taxes:
        fields["tax_total"] = {"value": str(tax_total) if tax_total is not None else None,
                               "evidence": taxes[0]["evidence"], "components": taxes}
    return {"fields": fields, "line_items": rows, "calculated_line_total": str(total) if total is not None else None,
            "warnings": warnings}


def _section(cell):
    if re.match(r"^(SUPPLIER|SELLER|BILLED FROM)\b", cell, re.I):
        return "supplier"
    if re.match(r"^(BUYER|BILL TO|CONSIGNEE|SHIP TO|REFERENCE|DISPATCH)\b", cell, re.I):
        return "other"
    return None


def _paired_blocks(lines, page, summary):
    """OCR often splits a summary table into a block of labels followed by a block of amounts."""
    for i in range(len(lines)):
        labels = []
        j = i
        while j < len(lines) and (not lines[j] or any(re.match(rf"^{lab}\s*$", lines[j], re.I) for _, lab in LABELS)):
            if lines[j]:
                labels.append((next(k for k, lab in LABELS if re.match(rf"^{lab}\s*$", lines[j], re.I)), lines[j]))
            j += 1
        if len(labels) < 2 or (i > 0 and lines[i - 1] and any(re.match(rf"^{lab}\s*$", lines[i - 1], re.I) for _, lab in LABELS)):
            continue
        values = []
        while j < len(lines) and len(values) < len(labels):
            if re.fullmatch(AMOUNT, lines[j]):
                values.append(lines[j])
            elif lines[j] and values:
                break
            j += 1
        if len(values) == len(labels):
            for (key, label), value in zip(labels, values):
                summary(key, value, page, f"{label} {value}")


def _text_rows(lines, page, did, rows, warnings, scanned):
    for line in lines:
        m = ROW.match(line)
        if not m:
            continue
        q, u, a = money(m["qty"]), money(m["rate"]), money(m["amount"])
        rows.append({"description": (m["desc"] or m["hsn"]).strip(), "hsn": m["hsn"], "quantity": str(q) if q is not None else None,
                     "unit": m["uom"], "unit_price": str(u) if u is not None else None, "gst_rate": m["gst"] + "%",
                     "amount": str(a) if a is not None else None, "evidence": [{"document_id": did, "page_number": page, "text": line}]})
        if q is None:
            warnings.append({"page_number": page, "message": "Quantity could not be read" + (" (OCR)" if scanned else ""), "text": line})
        elif u is not None and a is not None and abs(q * u - a) > Decimal("0.01"):
            warnings.append({"page_number": page, "message": "Line amount differs from quantity × unit price", "text": line})


def _table_rows(table, page, did, rows, warnings):
    if not table:
        return
    header = [str(x or "").lower().strip() for x in table[0]]

    def col(pattern):
        return next((i for i, h in enumerate(header) if re.search(pattern, h)), None)

    di, qi, ui, ai = map(col, [r"description", r"qty|quantity", r"unit price|rate", r"amount|taxable"])
    if di is None or ai is None:
        return
    for row in table[1:]:
        def cell(i):
            return str(row[i] or "").strip() if i is not None and i < len(row) else ""
        if not cell(di):
            continue
        q = money(cell(qi).split()[0] if cell(qi) else "")
        u, a = money(cell(ui)), money(cell(ai))
        anchor = " | ".join(str(x or "") for x in row)
        rows.append({"description": cell(di), "quantity": str(q) if q is not None else None,
                     "unit_price": str(u) if u is not None else None, "amount": str(a) if a is not None else None,
                     "evidence": [{"document_id": did, "page_number": page, "text": anchor}]})
        if None not in (q, u, a) and abs(q * u - a) > Decimal("0.01"):
            warnings.append({"page_number": page, "message": "Line amount differs from quantity × unit price", "text": anchor})
