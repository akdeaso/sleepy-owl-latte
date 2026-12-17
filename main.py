"""Validator dan penyalin entry gambar Sleepy Owl Latte.

Artwork: burung hantu barista kecil mengantuk berapron teal menuang
susu kukus ke mug keramik raksasa; satu mata setengah tertutup, satu
mata lebar, bulu acak, dan hati latte krim yang meluncur menyamping
ke bibir mug. Judul: "The Heart Slid Sideways. He Was Awake for
Half of It." Modul ini memeriksa entry.png (PNG sah, <=1 MiB,
<=1024x1024, CRC tiap chunk) lalu menyalinnya atomik ke output.
"""

import os
import struct
import sys
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_FILE_BYTES = 1048576  # 1 MiB
MAX_DIMENSION = 1024
OUTPUT_FILENAME = "entry.png"


class EntryError(Exception):
    """Kesalahan validasi entry yang pesannya aman ditampilkan."""


def parse_png(data):
    """Periksa struktur PNG dan kembalikan pasangan (lebar, tinggi).

    Pemeriksaan meliputi signature, batas ukuran berkas, dimensi pada
    IHDR, keberadaan minimal satu chunk IDAT, serta perjalanan tabel
    chunk sampai IEND tanpa byte sisa di belakangnya. Setiap chunk
    juga diverifikasi CRC32-nya (dihitung atas tipe chunk diikuti
    datanya) terhadap CRC yang tersimpan di berkas, sehingga kerusakan
    byte sekecil apa pun di dalam chunk akan tertangkap, bukan hanya
    kerusakan struktur luarnya.
    """
    if len(data) > MAX_FILE_BYTES:
        raise EntryError(
            f"entry.png terlalu besar: {len(data)} byte "
            f"(maksimum {MAX_FILE_BYTES} byte)"
        )
    if len(data) < len(PNG_SIGNATURE) or not data.startswith(PNG_SIGNATURE):
        raise EntryError("entry.png tidak diawali signature PNG yang benar")

    offset = len(PNG_SIGNATURE)
    width = None
    height = None
    seen_idat = False
    first_chunk = True

    while True:
        # Setiap chunk minimal berisi panjang (4), tipe (4), CRC (4).
        if offset + 12 > len(data):
            raise EntryError("data PNG terpotong sebelum chunk berikutnya")
        (chunk_length,) = struct.unpack_from(">I", data, offset)
        chunk_type = data[offset + 4 : offset + 8]
        chunk_start = offset + 8
        chunk_end = chunk_start + chunk_length
        if chunk_end + 4 > len(data):
            raise EntryError(
                f"chunk {chunk_type!r} melampaui akhir berkas PNG"
            )
        chunk_data = data[chunk_start:chunk_end]

        # CRC tersimpan berada tepat setelah data chunk; nilai yang
        # benar adalah CRC32 atas empat byte tipe diikuti data chunk.
        (stored_crc,) = struct.unpack_from(">I", data, chunk_end)
        computed_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if computed_crc != stored_crc:
            raise EntryError(
                f"CRC chunk {chunk_type.decode('ascii', 'replace')} "
                f"tidak cocok: tersimpan {stored_crc:#010x}, "
                f"terhitung {computed_crc:#010x}"
            )

        if first_chunk and chunk_type != b"IHDR":
            raise EntryError("chunk pertama PNG harus IHDR")
        first_chunk = False

        if chunk_type == b"IHDR":
            if width is not None:
                raise EntryError("PNG memiliki lebih dari satu chunk IHDR")
            if chunk_length < 8:
                raise EntryError("chunk IHDR terlalu pendek untuk dimensi")
            width, height = struct.unpack_from(">II", chunk_data, 0)
            for label, value in (("lebar", width), ("tinggi", height)):
                if not 1 <= value <= MAX_DIMENSION:
                    raise EntryError(
                        f"{label} gambar {value} di luar rentang "
                        f"1..{MAX_DIMENSION}"
                    )
        elif chunk_type == b"IDAT":
            seen_idat = True
        elif chunk_type == b"IEND":
            offset = chunk_end + 4
            break

        offset = chunk_end + 4

    if width is None or height is None:
        raise EntryError("PNG tidak memiliki chunk IHDR")
    if not seen_idat:
        raise EntryError("PNG tidak memiliki chunk IDAT")
    if offset != len(data):
        raise EntryError(
            f"ada {len(data) - offset} byte sisa setelah chunk IEND"
        )
    return width, height


def copy_entry(source_path, output_dir):
    """Validasi entry lalu salin atomik ke direktori output.

    Penulisan dilakukan ke berkas staging di direktori tujuan yang
    sama, kemudian diganti namanya dengan ``os.replace`` supaya
    pembaca tidak pernah melihat berkas setengah jadi. Setelah itu
    byte hasil dibaca kembali dan dibandingkan dengan sumber.
    """
    try:
        data = source_path.read_bytes()
    except OSError as exc:
        raise EntryError(f"tidak bisa membaca {source_path}: {exc}") from exc

    width, height = parse_png(data)

    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / OUTPUT_FILENAME
    staging = output_dir / (OUTPUT_FILENAME + ".staging")
    try:
        staging.write_bytes(data)
        os.replace(staging, destination)
    except OSError as exc:
        raise EntryError(f"tidak bisa menulis {destination}: {exc}") from exc

    written = destination.read_bytes()
    if written != data:
        raise EntryError("byte hasil salinan berbeda dari entry.png sumber")
    return destination, len(data), width, height


def main():
    """Titik masuk program; kembalikan kode keluar proses."""
    here = Path(__file__).resolve().parent
    source = here / OUTPUT_FILENAME
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    try:
        destination, size, width, height = copy_entry(source, output_dir)
    except EntryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"entry.png valid dan tersalin: {destination} "
        f"({size} byte, {width}x{height})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
