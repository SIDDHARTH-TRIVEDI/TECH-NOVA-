"""Checks uploaded files: approved types only, and the content must match the name."""

from typing import BinaryIO

KINDS = {
    "image": {"png", "jpg", "jpeg", "gif", "webp", "bmp"},
    "pdf": {"pdf"},
    "document": {"doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "rtf"},
    "video": {"mp4", "mov", "webm", "avi", "mkv"},
    "audio": {"mp3", "wav", "ogg", "m4a", "flac"},
    "log": {"log", "txt", "csv", "json", "xml", "evtx", "pcap", "pcapng"},
    "email": {"eml", "msg"},
    "archive": {"zip", "7z", "gz"},
}
EXTENSIONS = {extension: kind for kind, group in KINDS.items() for extension in group}
ZIP, OLE = [(0, b"PK\x03\x04")], [(0, b"\xd0\xcf\x11\xe0")]
SIGNATURES = {
    "png": [(0, b"\x89PNG\r\n\x1a\n")], "jpg": [(0, b"\xff\xd8\xff")], "jpeg": [(0, b"\xff\xd8\xff")],
    "gif": [(0, b"GIF8")], "webp": [(8, b"WEBP")], "bmp": [(0, b"BM")], "pdf": [(0, b"%PDF-")],
    "docx": ZIP, "xlsx": ZIP, "pptx": ZIP, "odt": ZIP, "zip": ZIP, "doc": OLE, "xls": OLE, "ppt": OLE, "msg": OLE,
    "rtf": [(0, b"{\\rtf")], "mp4": [(4, b"ftyp")], "mov": [(4, b"ftyp"), (4, b"moov"), (4, b"mdat")],
    "m4a": [(4, b"ftyp")], "webm": [(0, b"\x1aE\xdf\xa3")], "mkv": [(0, b"\x1aE\xdf\xa3")], "avi": [(8, b"AVI ")],
    "wav": [(8, b"WAVE")], "ogg": [(0, b"OggS")], "flac": [(0, b"fLaC")], "7z": [(0, b"7z\xbc\xaf\x27\x1c")],
    "gz": [(0, b"\x1f\x8b")], "evtx": [(0, b"ElfFile\x00")],
    "pcap": [(0, b"\xd4\xc3\xb2\xa1"), (0, b"\xa1\xb2\xc3\xd4"), (0, b"\x4d\x3c\xb2\xa1")],
    "pcapng": [(0, b"\x0a\x0d\x0d\x0a")], "mp3": [(0, b"ID3"), (0, b"\xff\xfb"), (0, b"\xff\xf3"), (0, b"\xff\xf2")],
}
TEXT = {"log", "txt", "csv", "json", "xml", "eml"}
PROGRAMS = (b"MZ", b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")
RESERVED = {"con", "prn", "aux", "nul"} | {f"{name}{n}" for name in ("com", "lpt") for n in range(1, 10)}


class FileRejected(ValueError):
    """The message is safe to show to users."""


def safe_name(name: str | None) -> str:
    """Only for display and downloads: stored files are named by their UUID."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"|?*').strip(" .")
    stem, dot, extension = name.rpartition(".")
    if not name or (stem or name).split(".")[0].lower() in RESERVED:
        name = f"file.{extension}" if dot else "file"
    if len(name) > 150:
        name = f"{stem[: 149 - len(extension)]}.{extension}" if dot and len(extension) < 10 else name[:150]
    return name


def check(name: str, stream: BinaryIO, size: int, max_mb: int) -> str:
    """Returns the kind of file, or raises FileRejected."""
    if size == 0:
        raise FileRejected("The file is empty")
    if size > max_mb * 1024 * 1024:
        raise FileRejected(f"The file is larger than {max_mb} MB")
    extension = name.rpartition(".")[2].lower() if "." in name else ""
    kind = EXTENSIONS.get(extension)
    if kind is None:
        raise FileRejected(
            f"“.{extension}” files are not accepted. Put unusual files in a .zip archive." if extension
            else "The file needs a name ending such as .pdf or .log"
        )
    stream.seek(0)
    head = stream.read(4096)
    stream.seek(0)
    if head.startswith(PROGRAMS):
        raise FileRejected("This is a program, whatever its name says. Put it in a protected .zip archive.")
    if expected := SIGNATURES.get(extension):
        if not any(head[offset : offset + len(magic)] == magic for offset, magic in expected):
            raise FileRejected(f"The content does not look like a real .{extension} file")
    elif extension in TEXT and b"\0" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise FileRejected(f"The content does not look like a text file, as .{extension} should be")
    return kind
