#!/usr/bin/env python3
"""Save an openpyxl workbook so that identical data gives an identical file.

An .xlsx is a ZIP archive, and a ZIP stores a modification time for every entry.
openpyxl writes the current clock into all of them and overwrites
``dcterms:modified`` in ``docProps/core.xml`` as it saves, whatever the
workbook's properties said a moment earlier. So a rebuild that changed nothing
still produces a different file, the workbook shows up as modified in every
commit, and a file that is always modified is one whose diff nobody reads —
which is exactly when a real change to a published table slips through.

This module comes from the figure-repository template, where it also pinned two
sources of run-to-run noise in matplotlib output. That half has been removed
here: this repository produces no figures, and keeping it meant importing
matplotlib on every run for nothing. It was not free — matplotlib was missing
from ``requirements.txt``, so the step worked on every machine that happened to
have it installed and failed in CI, which has only what is pinned.

Usage, in place of ``workbook.save(path)``::

    import n4o_repro
    n4o_repro.save_workbook(workbook, path)
"""

from __future__ import annotations

import datetime
import re
import shutil
import zipfile
from pathlib import Path

# The fixed timestamp written into the workbook: obviously synthetic, so nobody
# reads it as the moment the file was really produced. 1980-01-01 is ZIP's own
# epoch; anything earlier cannot be stored in the format at all.
FIXED_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


def _normalise_archive(path: Path, timestamp=FIXED_TIMESTAMP) -> None:
    """Rewrite a ZIP archive with a fixed modification time on every entry.

    Order, names and compression are preserved exactly; only the clock changes.
    ``docProps/core.xml`` is patched as well, for the reason in the module
    docstring. Done as a rewrite rather than by patching openpyxl, so it keeps
    working across library versions.
    """
    stamp = ("%04d-%02d-%02dT%02d:%02d:%02dZ" % timestamp).encode("utf-8")

    def pin_dates(name: str, payload: bytes) -> bytes:
        if name != "docProps/core.xml":
            return payload
        for field in (b"created", b"modified"):
            payload = re.sub(
                rb"(<dcterms:" + field + rb"[^>]*>)[^<]*(</dcterms:" + field + rb">)",
                rb"\g<1>" + stamp + rb"\g<2>", payload)
        return payload

    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".repro")
    with zipfile.ZipFile(path) as source:
        entries = [(info, pin_dates(info.filename, source.read(info.filename)))
                   for info in source.infolist()]
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED,
                         allowZip64=True, compresslevel=6) as out:
        for info, payload in entries:
            fixed = zipfile.ZipInfo(info.filename, date_time=timestamp)
            fixed.compress_type = info.compress_type
            # A ZIP entry records the operating system that wrote it and the
            # file mode, and both differ between Windows and Linux. Pinned here,
            # together with an explicit compression level, so that as much of
            # the archive as this module controls is the same everywhere.
            #
            # What it cannot pin is the deflate output itself: that comes from
            # whichever zlib the interpreter was built against, and two versions
            # may compress the same bytes into different, equally valid streams.
            # The workbook is therefore the one artefact whose bytes may still
            # differ across platforms — see the note in .github/workflows/
            # build.yml.
            fixed.create_system = 3          # Unix, everywhere
            fixed.external_attr = 0o644 << 16
            out.writestr(fixed, payload)
    shutil.move(str(temporary), str(path))


def save_workbook(workbook, path, timestamp=FIXED_TIMESTAMP):
    """Pin the document properties, save, then rewrite the archive."""
    fixed = datetime.datetime(*timestamp)
    workbook.properties.created = fixed
    workbook.properties.modified = fixed
    workbook.save(path)
    _normalise_archive(Path(path), timestamp)
    return path
