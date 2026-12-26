import re

MAGIC_SIGNATURES = {
    "pdf": [b"%PDF-"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "docx": [b"PK\x03\x04", b"PK\x05\x06"],
    "doc": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
}


def validate_name(name):
    return bool(re.fullmatch(r"[A-Za-z .'-]{2,80}", str(name or "").strip()))


def validate_email(email):
    return bool(
        re.fullmatch(
            r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
            str(email or "").strip().lower(),
        )
    )


def validate_password(password):
    return isinstance(password, str) and len(password) >= 6


def validate_marks(marks, max_marks):
    try:
        marks = float(marks)
        max_marks = float(max_marks)
        return 0.0 <= marks <= max_marks
    except (TypeError, ValueError):
        return False


def validate_code(code):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{2,20}", str(code or "").strip()))


def validate_id(value):
    try:
        return int(value) > 0
    except (TypeError, ValueError):
        return False


def validate_file_signature(file_storage, extension):
    """Verify file magic bytes match expected extension without consuming stream."""
    ext = (extension or "").lower().lstrip(".")
    sigs = MAGIC_SIGNATURES.get(ext)
    if not sigs:
        return False
    stream = file_storage.stream
    pos = stream.tell()
    try:
        head = stream.read(16)
    finally:
        stream.seek(pos)
    return any(head.startswith(sig) for sig in sigs)
