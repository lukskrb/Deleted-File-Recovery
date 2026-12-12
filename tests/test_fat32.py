
from pathlib import Path

import pytest

from fat32 import (
    parse_boot_sector,
    get_cluster_offset,
    get_fat_start_offset,
    read_fat_entry,
    is_free_cluster,
    get_total_clusters,
    get_free_clusters,
    validate_cluster_offsets,
    validate_fat_capacity,
)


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


def test_is_free_cluster(fat32_metadata):
    bytes_per_sector = fat32_metadata[0]
    reserved_sector_count = fat32_metadata[4]
    fat_start_offset = get_fat_start_offset(
        reserved_sector_count, bytes_per_sector
    )

    assert is_free_cluster(2, IMAGE_PATH, fat_start_offset) is False
    assert is_free_cluster(3, IMAGE_PATH, fat_start_offset) is True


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


def test_get_free_clusters(fat32_metadata):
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

    free_clusters = get_free_clusters(
        IMAGE_PATH, total_clusters, fat_start_offset
    )

    assert len(free_clusters) == 127_168
    assert free_clusters[:5] == [3, 4, 5, 6, 7]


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
