"""Server-side upload validation for weekly report PDFs."""
from django.core.exceptions import ValidationError

MAX_PDF_BYTES = 5 * 1024 * 1024  # 5 MB


def validate_pdf(file):
    name = (getattr(file, "name", "") or "").lower()
    if not name.endswith(".pdf"):
        raise ValidationError("Only .pdf files are allowed.")
    if file.size > MAX_PDF_BYTES:
        raise ValidationError("File is too large (maximum 5 MB).")
    file.seek(0)
    header = file.read(5)
    file.seek(0)
    if header != b"%PDF-":   # check real content, not just the extension
        raise ValidationError("File content is not a valid PDF.")
