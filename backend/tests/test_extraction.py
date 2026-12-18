"""Phase 5: structured extraction rules (entity roles, totals reconciliation, OCR rows, nulls)."""
from app.structured import structured

NATIVE = """ SUPPLIER / BILLED FROM                            REFERENCE / DISPATCH
 Legal name: Dockstep Industrial Footwear          Document no.: DS-119
 GSTIN sample: 05DEMOX0119D1ZX                     PO / Original invoice: PO-DS-119
 BUYER / BILL TO                                   CONSIGNEE / SHIP TO
 Name: Juniper Transit                             Manufacturer: Lockstep Footwear Works
 Net taxable value                                     -1,782.00
 IGST on taxable rows                                    -320.76
 Amount due as printed                                 -2,102.76"""

SCANNED = """HSN Qty/UOM Rate INR GST Taxable
4407 40 EA 365.00 18% 14,600.00
4412 1B EA 700.00 18% 9,100.00
4421 37 EA 192.00 18% 7,000.00

Amount INR

Net taxable value
IGST on taxable rows
Amount due as printed

30,700.00
5,526.00
36,301.00"""


def test_two_column_roles_keep_supplier_and_manufacturer_apart():
    r = structured([{"page_number": 1, "transcription": NATIVE, "method": "native", "tables": []}], "d")
    f = {k: v["value"] for k, v in r["fields"].items()}
    assert f["vendor_name"] == "Dockstep Industrial Footwear"
    assert f["manufacturer"] == "Lockstep Footwear Works"
    assert f["invoice_number"] == "DS-119" and f["original_invoice"] == "PO-DS-119"
    assert f["tax_total"] == "-320.76"
    assert not r["warnings"]  # -1782.00 + -320.76 == -2102.76


def test_scanned_summary_blocks_and_discrepancy_warning_without_correction():
    r = structured([{"page_number": 2, "transcription": SCANNED, "method": "ocr", "tables": []}], "d")
    assert r["fields"]["reported_total"]["value"] == "36,301.00"  # printed value is kept
    messages = [w["message"] for w in r["warnings"]]
    assert any("difference 75.00" in m for m in messages)
    assert any("Quantity could not be read" in m for m in messages)  # "1B" is an OCR misread, not a number
    assert any("differs from quantity" in m for m in messages)  # 37 x 192.00 != 7,000.00
    assert r["line_items"][1]["quantity"] is None
    assert r["calculated_line_total"] == "30700.00"
