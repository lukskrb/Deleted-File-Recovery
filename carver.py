from fat32 import search_free_clusters, get_total_clusters, get_fat_start_offset, parse_boot_sector
from pathlib import Path
import json
from scripts.generate_manifest import calculate_sha256

def read_png_chunk(data, offset):
    """Read a PNG chunk from bytes at a given offset.

    A PNG chunk consists of a 4-byte length, 4-byte type, chunk data, and a
    4-byte CRC. Length is interpreted as a big-endian unsigned integer.

    Args:
        data: Bytes containing PNG data.
        offset: Byte offset where the chunk header starts.

    Returns:
        A tuple ``(chunk_length, chunk_type, chunk_data, chunk_crc, chunk_end)``
        where ``chunk_end`` is the offset immediately after the chunk.

    Raises:
        ValueError: If the chunk header or chunk payload is incomplete.
    """
    if offset + 8 > len(data):
        raise ValueError("Incomplete PNG chunk header")

    chunk_length = int.from_bytes(data[offset: offset+4], "big")
    chunk_type = data[offset+4: offset+8]

    chunk_end = offset + 12 + chunk_length

    if chunk_end > len(data):
        raise ValueError("Incomplete PNG chunk data")

    chunk_data = data[offset+8: offset+8+chunk_length]
    chunk_crc = data[offset+8+chunk_length:chunk_end]

    return chunk_length, chunk_type, chunk_data, chunk_crc, chunk_end

def find_png_end(data, start_offset):
    """Find the end offset of a PNG image within byte data.

    The function validates the PNG signature at ``start_offset`` and then walks
    chunks sequentially until it reaches an ``IEND`` chunk.

    Args:
        data: Bytes containing PNG data.
        start_offset: Byte offset where the PNG signature is expected.

    Returns:
        The offset immediately after the ``IEND`` chunk (end of the PNG).

    Raises:
        ValueError: If the PNG signature is invalid, chunk data is incomplete,
            or the ``IEND`` chunk is malformed.
    """
    png_signature = b"\x89PNG\r\n\x1a\n"

    if data[start_offset: start_offset+8] != png_signature:
        raise ValueError("Invalid PNG signature")

    offset = start_offset+8

    while True:
        chunk_length, chunk_type, chunk_data, chunk_crc, chunk_end = read_png_chunk(data, offset)

        offset = chunk_end

        if chunk_type == b"IEND":
            if chunk_length != 0:
                raise ValueError("Invalid IEND chunk length")

            return offset

def carve_png(image_path, start_offset, output_path):
    """Carve a PNG file from an image/blob and write it to disk.

    Reads bytes from ``image_path`` starting at ``start_offset``, determines the
    PNG end by parsing chunks, and writes the carved PNG bytes to ``output_path``.

    Args:
        image_path: Path to the source image or disk image.
        start_offset: Byte offset where the PNG signature starts.
        output_path: Destination path for the carved PNG file.

    Raises:
        ValueError: If the PNG data is invalid or incomplete.
        OSError: If reading the source or writing the output fails.
    """
    with open(image_path, "rb") as f:
        f.seek(start_offset)
        data = f.read()

    end = find_png_end(data, 0)
    png = data[:end]

    with open(output_path, "wb") as f:
        f.write(png)


if __name__ == "__main__":
    ROOT_DIR = Path(__file__).resolve().parent
    bytes_per_sector, cluster_size, data_start_offset, root_dir_first_cluster_number, reserved_sector_count, sectors_per_cluster, number_of_fats, sectors_occupied_by_one_fat, total_sectors = parse_boot_sector(
        ROOT_DIR / "test_data" / "disk.img")
    image_path = ROOT_DIR / "test_data" / "disk.img"
    fat_start_offset = get_fat_start_offset(reserved_sector_count, bytes_per_sector)
    total_clusters = get_total_clusters(
        total_sectors,
        sectors_per_cluster,
        reserved_sector_count,
        number_of_fats,
        sectors_occupied_by_one_fat
    )
    offsets = search_free_clusters(image_path, total_clusters, fat_start_offset, bytes_per_sector, sectors_occupied_by_one_fat, data_start_offset, cluster_size)

    output_path = Path("recovered") / "recovered_test.png"
    output_path.parent.mkdir(exist_ok=True)

    carve_png(image_path, offsets["PNG"][0], output_path)

    with open("test_data/manifest.json", "r") as f:
        manifest = json.load(f)

    print()

    print(calculate_sha256(output_path))
    print(manifest["files"][2]["sha256"])
    print(calculate_sha256(output_path) == manifest["files"][2]["sha256"])