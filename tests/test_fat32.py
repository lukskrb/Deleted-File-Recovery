
from pathlib import Path

import pytest

from fat32 import (
    parse_boot_sector,
    get_cluster_offset,
    get_fat_start_offset,
    read_fat_entry,
    get_total_clusters,
    validate_cluster_offsets,
    validate_fat_capacity,
    get_free_clusters,
    read_cluster,
    search_free_clusters
)

from scanner import FILE_SIGNATURES


ROOT_DIR = Path(__file__).resolve().parent.parent
IMAGE_PATH = ROOT_DIR / "test_data" / "disk.img"


@pytest.fixture
def fat32_metadata():
    return parse_boot_sector(IMAGE_PATH)


def test_parse_boot_sector(fat32_metadata):
    (
        bytes_per_sector,
        cluster_size,
        data_start_offset,
        root_dir_first_cluster_number,
        reserved_sector_count,
        sectors_per_cluster,
        number_of_fats,
        sectors_occupied_by_one_fat,
        total_sectors,
    ) = fat32_metadata

    assert bytes_per_sector == 512
    assert cluster_size == 512
    assert data_start_offset == 1_057_792
    assert root_dir_first_cluster_number == 2
    assert reserved_sector_count == 32
    assert sectors_per_cluster == 1
    assert number_of_fats == 2
    assert sectors_occupied_by_one_fat == 1017
    assert total_sectors == 131_072


def test_parse_boot_sector_rejects_invalid_signature(tmp_path):
    invalid_image = tmp_path / "invalid.img"
    boot_sector = bytearray(512)

    boot_sector[510:512] = b"\x00\x00"
    invalid_image.write_bytes(boot_sector)

    with pytest.raises(ValueError, match="Invalid boot sector signature"):
        parse_boot_sector(invalid_image)


def test_parse_boot_sector_rejects_incomplete_image(tmp_path):
    invalid_image = tmp_path / "incomplete.img"
    invalid_image.write_bytes(b"\x00" * 100)

    with pytest.raises(ValueError, match="boot sector is incomplete"):
        parse_boot_sector(invalid_image)


def test_get_cluster_offset(fat32_metadata):
    _, cluster_size, data_start_offset, *_ = fat32_metadata

    assert get_cluster_offset(2, data_start_offset, cluster_size) == 1_057_792
    assert get_cluster_offset(3, data_start_offset, cluster_size) == 1_058_304
    assert get_cluster_offset(4, data_start_offset, cluster_size) == 1_058_816


@pytest.mark.parametrize("cluster_number", [0, 1, -1, 2.5, True])
def test_get_cluster_offset_rejects_invalid_cluster_numbers(cluster_number):
    with pytest.raises(ValueError):
        get_cluster_offset(cluster_number, 1_057_792, 512)


def test_get_fat_start_offset(fat32_metadata):
    bytes_per_sector = fat32_metadata[0]
    reserved_sector_count = fat32_metadata[4]

    assert get_fat_start_offset(
        reserved_sector_count, bytes_per_sector
    ) == 16_384


def test_read_fat_entry(fat32_metadata):
    bytes_per_sector = fat32_metadata[0]
    reserved_sector_count = fat32_metadata[4]
    fat_start_offset = get_fat_start_offset(
        reserved_sector_count, bytes_per_sector
    )

    # Root directory cluster 2 is marked as end-of-chain.
    assert read_fat_entry(IMAGE_PATH, 2, fat_start_offset) == 0x0FFFFFFF


def test_read_fat_entry_rejects_invalid_cluster_number():
    with pytest.raises(ValueError, match="Invalid cluster number"):
        read_fat_entry(IMAGE_PATH, -1, 16_384)


def test_get_total_clusters(fat32_metadata):
    (
        _,
        _,
        _,
        _,
        reserved_sector_count,
        sectors_per_cluster,
        number_of_fats,
        sectors_occupied_by_one_fat,
        total_sectors,
    ) = fat32_metadata

    result = get_total_clusters(
        total_sectors,
        sectors_per_cluster,
        reserved_sector_count,
        number_of_fats,
        sectors_occupied_by_one_fat,
    )

    assert result == 129_006


def test_validate_cluster_offsets(fat32_metadata):
    (
        _,
        cluster_size,
        data_start_offset,
        _,
        reserved_sector_count,
        sectors_per_cluster,
        number_of_fats,
        sectors_occupied_by_one_fat,
        total_sectors,
    ) = fat32_metadata

    total_clusters = get_total_clusters(
        total_sectors,
        sectors_per_cluster,
        reserved_sector_count,
        number_of_fats,
        sectors_occupied_by_one_fat,
    )

    first_offset, last_offset = validate_cluster_offsets(
        IMAGE_PATH, total_clusters, data_start_offset, cluster_size
    )

    assert first_offset == 1_057_792
    assert last_offset == 67_108_352


def test_validate_fat_capacity(fat32_metadata):
    (
        bytes_per_sector,
        _,
        _,
        _,
        _,
        _,
        _,
        sectors_occupied_by_one_fat,
        total_sectors,
    ) = fat32_metadata

    total_clusters = 129_006

    capacity = validate_fat_capacity(
        total_clusters,
        bytes_per_sector,
        sectors_occupied_by_one_fat,
    )

    assert capacity == 130_176


def test_validate_fat_capacity_rejects_too_small_fat():
    with pytest.raises(ValueError, match="FAT table is too small"):
        validate_fat_capacity(
            total_clusters=1000,
            bytes_per_sector=512,
            sectors_occupied_by_one_fat=1,
        )

def test_get_free_clusters_optimized(fat32_metadata):
    (
        bytes_per_sector,
        _,
        _,
        _,
        reserved_sector_count,
        sectors_per_cluster,
        number_of_fats,
        sectors_occupied_by_one_fat,
        total_sectors,
    ) = fat32_metadata

    total_clusters = get_total_clusters(
        total_sectors,
        sectors_per_cluster,
        reserved_sector_count,
        number_of_fats,
        sectors_occupied_by_one_fat,
    )

    fat_start_offset = get_fat_start_offset(
        reserved_sector_count, bytes_per_sector
    )

    result = get_free_clusters(
        IMAGE_PATH,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_occupied_by_one_fat,
    )

    assert len(result) == 127_168
    assert result[:5] == [3, 4, 5, 6, 7]

def test_read_cluster(fat32_metadata):
    (_, cluster_size, data_start_offset, _, _, _, _, _, _) = fat32_metadata

    cluster_data = read_cluster(
        IMAGE_PATH,
        3,
        data_start_offset,
        cluster_size
    )

    assert isinstance(cluster_data, bytes)
    assert len(cluster_data) == cluster_size

def test_read_cluster_returns_correct_data(fat32_metadata):
    (_, cluster_size, data_start_offset, _, _, _, _, _, _) = fat32_metadata
    cluster_number = 3

    cluster_data = read_cluster(
        IMAGE_PATH,
        cluster_number,
        data_start_offset,
        cluster_size,
    )

    expected_offset = data_start_offset + (cluster_number - 2) * cluster_size
    with open(IMAGE_PATH, "rb") as f:
        f.seek(expected_offset)
        expected = f.read(cluster_size)

    assert cluster_data == expected


def create_search_test_image(tmp_path, include_free_signatures=True):
    image_path = tmp_path / "search_test.img"

    bytes_per_sector = 512
    sectors_per_fat = 1
    fat_start_offset = 0
    data_start_offset = 512
    cluster_size = 512
    total_clusters = 3

    image_data = bytearray(data_start_offset + total_clusters * cluster_size)

    # Cluster 2 is allocated.
    image_data[2 * 4:2 * 4 + 4] = (0x0FFFFFFF).to_bytes(4, "little")

    if include_free_signatures:
        # JPEG signature in cluster 3, at local offset 10.
        jpeg_offset = data_start_offset + cluster_size + 10
        image_data[jpeg_offset:jpeg_offset + 2] = b"\xff\xd8"

        # PNG signature in cluster 4, at local offset 20.
        png_offset = data_start_offset + 2 * cluster_size + 20
        image_data[png_offset:png_offset + 8] = b"\x89PNG\r\n\x1a\n"

    # PDF signature in allocated cluster 2.
    pdf_offset = data_start_offset + 5
    image_data[pdf_offset:pdf_offset + 5] = b"%PDF-"

    image_path.write_bytes(image_data)

    return image_path, total_clusters, fat_start_offset, bytes_per_sector, sectors_per_fat, data_start_offset, cluster_size

def test_search_free_clusters_finds_signatures(tmp_path):
    (
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_per_fat,
        data_start_offset,
        cluster_size
    ) = create_search_test_image(tmp_path)

    results = search_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_per_fat,
        data_start_offset,
        cluster_size
    )

    assert results["JPEG"] == [data_start_offset + cluster_size + 10]
    assert results["PNG"] == [data_start_offset + 2 * cluster_size + 20]
    assert results["PDF"] == []


def test_search_free_clusters_ignores_allocated_clusters(tmp_path):
    (
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_per_fat,
        data_start_offset,
        cluster_size
    ) = create_search_test_image(tmp_path, include_free_signatures=False)

    results = search_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_per_fat,
        data_start_offset,
        cluster_size
    )

    assert results["JPEG"] == []
    assert results["PNG"] == []
    assert results["PDF"] == []

def test_search_free_clusters_finds_signature_across_cluster_boundary(tmp_path):
    (
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_per_fat,
        data_start_offset,
        cluster_size
    ) = create_search_test_image(tmp_path, include_free_signatures=False)

    png_signature = FILE_SIGNATURES["PNG"]
    png_offset = data_start_offset + 2 * cluster_size - 3

    with open(image_path, "r+b") as image_file:
        image_file.seek(png_offset)
        image_file.write(png_signature)

    results = search_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_per_fat,
        data_start_offset,
        cluster_size
    )

    assert results["PNG"] == [png_offset]