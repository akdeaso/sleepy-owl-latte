"""Validator and publisher for the Sleepy Owl Latte entry artwork.

The artwork shows a sleepy owl wearing a teal apron behind a latte cup:
one eye is half closed while the other eye is wide open, and the latte
heart has slid sideways across the foam.  The submission title is
"The Heart Slid Sideways. He Was Awake for Half of It."

This script validates the sibling ``entry.png`` file (existence, size,
PNG signature, per-chunk CRC32 checksums, IHDR dimensions, and the
presence of IDAT and IEND chunks) and, only when every check passes,
atomically copies it to ``$MAKEFUN_OUTPUT_DIR/entry.png`` (default
``/output/entry.png``).  Any failure prints a clear message to stderr
and exits nonzero.  Standard library only.
"""

import binascii
import os
import struct
import sys
import tempfile
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_SIZE_BYTES = 1048576
MAX_DIMENSION = 1024
IHDR_DATA_LENGTH = 13


def validate_png(path: Path) -> bytes:
    """Return the raw bytes of *path* if it is a well-formed PNG.

    Raises ValueError with a specific message describing the first
    problem found: missing file, bad size, bad signature, truncated
    chunk, CRC32 mismatch, a non-IHDR first chunk, out-of-range IHDR
    dimensions, or a missing IDAT/IEND chunk.
    """
    if not path.is_file():
        raise ValueError(f"entry image not found: {path}")

    data = path.read_bytes()
    size = len(data)
    if size == 0:
        raise ValueError(f"entry image is empty: {path}")
    if size > MAX_SIZE_BYTES:
        raise ValueError(
            f"entry image is {size} bytes, over the {MAX_SIZE_BYTES}-byte limit"
        )

    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("entry image does not start with the PNG signature")

    offset = len(PNG_SIGNATURE)
    first_chunk = True
    seen_idat = False
    seen_iend = False

    while offset < size:
        if size - offset < 8:
            raise ValueError(
                f"truncated chunk header at offset {offset}: "
                f"only {size - offset} byte(s) remain"
            )
        (chunk_length,) = struct.unpack(">I", data[offset : offset + 4])
        chunk_type = data[offset + 4 : offset + 8]
        type_name = chunk_type.decode("ascii", errors="replace")

        data_start = offset + 8
        data_end = data_start + chunk_length
        crc_end = data_end + 4
        if crc_end > size:
            raise ValueError(
                f"truncated {type_name} chunk at offset {offset}: "
                f"declared {chunk_length} data bytes run past end of file"
            )
        chunk_data = data[data_start:data_end]

        (stored_crc,) = struct.unpack(">I", data[data_end:crc_end])
        computed_crc = binascii.crc32(chunk_type)
        computed_crc = binascii.crc32(chunk_data, computed_crc) & 0xFFFFFFFF
        if computed_crc != stored_crc:
            raise ValueError(
                f"CRC32 mismatch in {type_name} chunk at offset {offset}: "
                f"stored {stored_crc:#010x}, computed {computed_crc:#010x}"
            )

        if first_chunk:
            if chunk_type != b"IHDR":
                raise ValueError(
                    f"first chunk must be IHDR, found {type_name} instead"
                )
            if chunk_length != IHDR_DATA_LENGTH:
                raise ValueError(
                    f"IHDR chunk must be {IHDR_DATA_LENGTH} bytes, "
                    f"found {chunk_length}"
                )
            width, height = struct.unpack(">II", chunk_data[:8])
            if not 1 <= width <= MAX_DIMENSION:
                raise ValueError(
                    f"IHDR width {width} is outside 1..{MAX_DIMENSION}"
                )
            if not 1 <= height <= MAX_DIMENSION:
                raise ValueError(
                    f"IHDR height {height} is outside 1..{MAX_DIMENSION}"
                )

        if chunk_type == b"IDAT":
            seen_idat = True
        elif chunk_type == b"IEND":
            if chunk_length != 0:
                raise ValueError(
                    f"IEND chunk must be empty, found {chunk_length} data bytes"
                )
            if crc_end != size:
                raise ValueError(
                    f"{size - crc_end} trailing byte(s) after IEND chunk; "
                    "the file must end exactly at IEND"
                )
            seen_iend = True
            break

        first_chunk = False
        offset = crc_end

    if first_chunk:
        raise ValueError("entry image contains no PNG chunks")
    if not seen_idat:
        raise ValueError("entry image has no IDAT chunk (no pixel data)")
    if not seen_iend:
        raise ValueError("entry image has no IEND chunk (file is incomplete)")

    return data


def main() -> int:
    source = Path(__file__).resolve().parent / "entry.png"
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    destination = output_dir / "entry.png"

    try:
        data = validate_png(source)
        dir_existed = output_dir.is_dir()
        output_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        if not dir_existed:
            # mkdir's mode is masked by umask (e.g. 027 gives 0750);
            # a directory we created must stay traversable by the grader.
            # A pre-existing directory (the grader's own) is left alone.
            os.chmod(output_dir, 0o755)
        fd, tmp_name = tempfile.mkstemp(
            dir=output_dir, prefix=".entry-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "wb") as tmp_file:
                tmp_file.write(data)
            # mkstemp creates the temp file with mode 0600; the grader
            # runs as a different user, so make the output world-readable
            # before atomically moving it into place.
            os.chmod(tmp_name, 0o644)
            os.replace(tmp_name, destination)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"wrote {destination} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
