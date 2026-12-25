"""Reading/writing text files while preserving encoding and line endings."""
import codecs
import locale

_BOMS16 = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)


def _detect(data):
    if data.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if data.startswith(_BOMS16):
        return "utf-16"
    candidates = ["utf-8"]
    try:
        pref = locale.getpreferredencoding(False)
        if pref and pref.lower().replace("-", "") != "utf8":
            candidates.append(pref)
    except Exception:
        pass
    candidates.append("cp1252")
    for enc in candidates:
        try:
            data.decode(enc)
            return enc
        except (UnicodeDecodeError, LookupError):
            continue
    return "latin-1"  # never fails


def read_file(path):
    """Return (text, encoding, newline). Text always uses '\\n'."""
    with open(str(path), "rb") as f:
        data = f.read()
    enc = _detect(data)
    text = data.decode(enc)
    if "\r\n" in text:
        newline = "\r\n"
    elif "\r" in text:
        newline = "\r"
    else:
        newline = "\n"
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, enc, newline


def write_file(path, text, encoding, newline):
    if newline != "\n":
        text = text.replace("\n", newline)
    data = text.encode(encoding)  # may raise UnicodeEncodeError
    with open(str(path), "wb") as f:
        f.write(data)


def looks_binary(path):
    try:
        with open(str(path), "rb") as f:
            chunk = f.read(8192)
    except OSError:
        return False
    if chunk.startswith(_BOMS16):
        return False
    return b"\0" in chunk
