"""Arabic invoice data extraction: PDF text layer in, structured JSON out.

Public API::

    from invoice_extractor import extract_invoice, write_invoices_csv

    invoice = extract_invoice("data/pdf/invoice_001.pdf")
    print(invoice.to_dict())
"""

from .export import invoice_to_json, write_invoices_csv, write_items_csv
from .invoice import extract_invoice, extract_invoice_ocr
from .models import Invoice, LineItem
from .normalize import clean, fold, parse_date, parse_number

__all__ = [
    "Invoice",
    "LineItem",
    "clean",
    "extract_invoice",
    "extract_invoice_ocr",
    "fold",
    "invoice_to_json",
    "parse_date",
    "parse_number",
    "write_invoices_csv",
    "write_items_csv",
]

__version__ = "1.0.0"
