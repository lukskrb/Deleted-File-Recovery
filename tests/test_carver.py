
import hashlib
import pytest

from carver import carve_png, find_png_end


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def create_chunk(chunk_type, data=b""):
    length = len(data).to_bytes(4, "big")
    crc = b"\x00\x00\x00\x00"
    return length + chunk_type + data + crc


def create_test_png():
    ihdr = create_chunk(b"IHDR", b"test header")
    idat = create_chunk(b"IDAT", b"test image data")
    iend = create_chunk(b"IEND")

    return PNG_SIGNATURE + ihdr + idat + iend


def test_carve_png_success(tmp_path):
    original_png = create_test_png()

    image_path = tmp_path / "disk.img"
    output_path = tmp_path / "recovered.png"

    image_path.write_bytes(b"\x00" * 100 + original_png)

    carve_png(image_path, 100, output_path)

    recovered_png = output_path.read_bytes()

    assert hashlib.sha256(recovered_png).digest() == (
        hashlib.sha256(original_png).digest()
    )


def test_find_png_end_invalid_signature():
    invalid_data = b"NOT A PNG FILE"

    with pytest.raises(ValueError):
        find_png_end(invalid_data, 0)


def test_carve_png_truncated_file(tmp_path):
    png_data = create_test_png()
    truncated_png = png_data[:-12]  # Uklanjamo IEND chunk

    image_path = tmp_path / "disk.img"
    output_path = tmp_path / "recovered.png"

    image_path.write_bytes(truncated_png)

    with pytest.raises(ValueError):
        carve_png(image_path, 0, output_path)
