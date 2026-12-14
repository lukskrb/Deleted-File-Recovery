from pathlib import Path
from scanner import scan, FILE_SIGNATURES, scan_file
import time

ROOT_DIR = Path(__file__).resolve().parent

def parse_boot_sector(image_path):
    """Parse a FAT32 boot sector and return filesystem layout metadata.

    Args:
        image_path: Path to the disk image to read.

    Returns:
        A tuple containing:
        (bytes_per_sector, cluster_size, data_start_offset,
        root_dir_first_cluster_number, reserved_sector_count,
        sectors_per_cluster, number_of_fats, sectors_occupied_by_one_fat,
        total_sectors).

    Raises:
        ValueError: If the boot sector is incomplete, has an invalid signature,
            or contains invalid FAT32 metadata fields.
        OSError: If the image file cannot be opened or read.
    """
    with open(image_path, "rb") as image_file:
        first_few_bytes = image_file.read(512)

    if len(first_few_bytes) != 512:
        raise ValueError("Invalid disk image: boot sector is incomplete")

    if first_few_bytes[510:512] != b"\x55\xAA":
        raise ValueError("Invalid boot sector signature")

    bytes_per_sector = int.from_bytes(first_few_bytes[11:13], "little")
    sectors_per_cluster = first_few_bytes[13]

    cluster_size = bytes_per_sector * sectors_per_cluster

    reserved_sector_count = int.from_bytes(first_few_bytes[14:16], "little")
    number_of_fats = first_few_bytes[16]
    sectors_occupied_by_one_fat = int.from_bytes(first_few_bytes[36:40], "little")
    root_dir_first_cluster_number = int.from_bytes(first_few_bytes[44:48], "little")

    data_start_sector = reserved_sector_count + (number_of_fats * sectors_occupied_by_one_fat)
    data_start_offset = data_start_sector * bytes_per_sector

    total_sectors = int.from_bytes(first_few_bytes[32:36], "little")

    if bytes_per_sector not in (512, 1024, 2048, 4096):
        raise ValueError("Invalid bytes per sector")

    if sectors_per_cluster == 0 or sectors_per_cluster & (sectors_per_cluster - 1):
        raise ValueError("Invalid sectors per cluster")

    if reserved_sector_count == 0:
        raise ValueError("Invalid reserved sector count")

    if number_of_fats == 0:
        raise ValueError("Invalid number of FATs")

    if sectors_occupied_by_one_fat == 0:
        raise ValueError("Invalid FAT size")

    if total_sectors == 0:
        raise ValueError("Invalid total sectors")

    return bytes_per_sector, cluster_size, data_start_offset, root_dir_first_cluster_number, reserved_sector_count, sectors_per_cluster, number_of_fats, sectors_occupied_by_one_fat, total_sectors

def get_cluster_offset(cluster_number, data_start_offset, cluster_size):
    """Calculate the byte offset of a data cluster in a FAT32 image.

    Args:
        cluster_number: Cluster number to locate (must be >= 2).
        data_start_offset: Byte offset where the data region begins.
        cluster_size: Size of one cluster in bytes.

    Returns:
        The absolute byte offset of the cluster in the image.

    Raises:
        ValueError: If ``cluster_number`` is not an integer >= 2.
    """
    if type(cluster_number) != int or cluster_number < 2:
        raise ValueError("Cluster number must be an integer greater than or equal to 2")

    return data_start_offset + (cluster_number - 2) * cluster_size

def get_fat_start_offset(reserved_sector_count, bytes_per_sector):
    """Calculate the byte offset where the first FAT begins.

    Args:
        reserved_sector_count: Number of reserved sectors before the FAT.
        bytes_per_sector: Sector size in bytes.

    Returns:
        The absolute byte offset of the first FAT.
    """
    return reserved_sector_count * bytes_per_sector

def read_fat_entry(image_path, cluster_number, fat_start_offset):
    """Read and decode a single FAT32 entry.

    Args:
        image_path: Path to the disk image.
        cluster_number: Cluster number whose FAT entry should be read.
        fat_start_offset: Byte offset of the first FAT.

    Returns:
        The 28-bit FAT entry value for ``cluster_number``.

    Raises:
        ValueError: If ``cluster_number`` is invalid or the FAT entry cannot be
            fully read.
        OSError: If the image file cannot be opened or read.
    """
    if type(cluster_number) != int or cluster_number < 0:
        raise ValueError("Invalid cluster number")

    fat_cluster_offset = fat_start_offset + (cluster_number * 4) # Each fat32 record is 4 bytes long

    with open(image_path, "rb") as image_file:
        image_file.seek(fat_cluster_offset)

        entry_bytes = image_file.read(4)

    if len(entry_bytes) != 4:
        raise ValueError("Could not read complete FAT entry")

    entry_value = int.from_bytes(entry_bytes, "little")
    entry_value = entry_value & 0x0FFFFFFF

    return entry_value

def get_total_clusters(total_sectors, sectors_per_cluster,
                       reserved_sector_count, number_of_fats,
                       sectors_occupied_by_one_fat):
    """Compute the number of data clusters in a FAT32 volume.

    Args:
        total_sectors: Total sectors in the filesystem.
        sectors_per_cluster: Number of sectors per cluster.
        reserved_sector_count: Number of reserved sectors.
        number_of_fats: Number of FAT copies.
        sectors_occupied_by_one_fat: Size of one FAT in sectors.

    Returns:
        The total number of clusters in the data region.

    Raises:
        ValueError: If the computed data area size is not positive.
    """
    data_sectors = (
        total_sectors
        - reserved_sector_count
        - (number_of_fats * sectors_occupied_by_one_fat)
    )

    if data_sectors <= 0:
        raise ValueError("Invalid FAT32 data area")

    return data_sectors // sectors_per_cluster

def get_free_clusters(image_path, total_clusters, fat_start_offset,
                                bytes_per_sector, sectors_occupied_by_one_fat):
    """Return a list of free cluster numbers by scanning the FAT table.

    The function reads the FAT table in one pass and treats entries with value
    ``0x00000000`` as free clusters.

    Args:
        image_path: Path to the disk image.
        total_clusters: Number of clusters in the data region.
        fat_start_offset: Byte offset of the first FAT.
        bytes_per_sector: Sector size in bytes.
        sectors_occupied_by_one_fat: Size of one FAT in sectors.

    Returns:
        A list of cluster numbers (starting at 2) whose FAT entries are free.

    Raises:
        ValueError: If the FAT table cannot be fully read.
        OSError: If the image file cannot be opened or read.
    """
    fat_size = bytes_per_sector * sectors_occupied_by_one_fat

    with open(image_path, "rb") as image_file:
        image_file.seek(fat_start_offset)
        fat_data = image_file.read(fat_size)

    if len(fat_data) != fat_size:
        raise ValueError("Could not read complete FAT table")

    free_clusters = []

    for cluster_number in range(2, total_clusters + 2):
        entry_offset = cluster_number * 4

        entry_value = int.from_bytes(
            fat_data[entry_offset:entry_offset + 4],
            "little"
        ) & 0x0FFFFFFF

        if entry_value == 0:
            free_clusters.append(cluster_number)

    return free_clusters

def validate_cluster_offsets(image_path, total_clusters, data_start_offset, cluster_size):
    """Validate that the cluster data range fits within the image file.

    Args:
        image_path: Path to the disk image.
        total_clusters: Number of clusters in the data region.
        data_start_offset: Byte offset where the data region begins.
        cluster_size: Size of one cluster in bytes.

    Returns:
        A tuple ``(first_cluster_offset, last_cluster_offset)`` for clusters 2
        and the final cluster in the data region.

    Raises:
        ValueError: If computed cluster offsets fall outside the image bounds.
        OSError: If the image file metadata cannot be read.
    """
    image_size = Path(image_path).stat().st_size

    first_cluster_offset = get_cluster_offset(
        2, data_start_offset, cluster_size
    )

    last_cluster_number = total_clusters + 1

    last_cluster_offset = get_cluster_offset(
        last_cluster_number, data_start_offset, cluster_size
    )

    last_cluster_end = last_cluster_offset + cluster_size

    if first_cluster_offset < 0 or last_cluster_end > image_size:
        raise ValueError("Cluster offsets exceed disk image boundaries")

    return first_cluster_offset, last_cluster_offset

def validate_fat_capacity(total_clusters, bytes_per_sector, sectors_occupied_by_one_fat):
    """Validate that the FAT is large enough to address all data clusters.

    Args:
        total_clusters: Number of clusters in the data region.
        bytes_per_sector: Sector size in bytes.
        sectors_occupied_by_one_fat: Size of one FAT in sectors.

    Returns:
        The number of 4-byte FAT entries the FAT can hold.

    Raises:
        ValueError: If the FAT capacity is too small for the data area.
    """
    fat_entry_capacity = sectors_occupied_by_one_fat * bytes_per_sector // 4

    if fat_entry_capacity < total_clusters + 2:
        raise ValueError("FAT table is too small for the data area")

    return fat_entry_capacity

def read_cluster(image_path, cluster_number, data_start_offset, cluster_size):
    """Read the raw bytes of a single cluster from a disk image.

    Args:
        image_path: Path to the disk image.
        cluster_number: Cluster number to read.
        data_start_offset: Byte offset where the data region begins.
        cluster_size: Size of one cluster in bytes.

    Returns:
        The cluster contents as bytes.

    Raises:
        ValueError: If the cluster number is invalid or the cluster cannot be
            fully read.
        OSError: If the image file cannot be opened or read.
    """
    cluster_offset = get_cluster_offset(
        cluster_number, data_start_offset, cluster_size
    )

    with open(image_path, "rb") as image_file:
        image_file.seek(cluster_offset)
        cluster_data = image_file.read(cluster_size)

    if len(cluster_data) != cluster_size:
        raise ValueError("Could not read complete cluster")

    return cluster_data

def read_free_cluster(image_path, free_clusters, data_start_offset, cluster_size):
    """Read multiple free clusters into a dictionary keyed by cluster number.

    Args:
        image_path: Path to the disk image.
        free_clusters: Iterable of cluster numbers to read.
        data_start_offset: Byte offset where the data region begins.
        cluster_size: Size of one cluster in bytes.

    Returns:
        A dictionary mapping each cluster number to its bytes content.

    Raises:
        ValueError: If any cluster cannot be located or fully read.
        OSError: If the image file cannot be opened or read.
    """
    cluster_data = {}

    for cluster_number in free_clusters:
        cluster_data[cluster_number] = read_cluster(
            image_path, cluster_number, data_start_offset, cluster_size
        )

    return cluster_data

def search_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_occupied_by_one_fat,
        data_start_offset,
        cluster_size
):
    """Scan free clusters for known file signatures and report absolute offsets.

    This reads free clusters one by one, scans each cluster's bytes using
    ``scanner.scan``, and converts any in-cluster match to an absolute image
    offset.

    Args:
        image_path: Path to the disk image.
        total_clusters: Number of clusters in the data region.
        fat_start_offset: Byte offset of the first FAT.
        bytes_per_sector: Sector size in bytes.
        sectors_occupied_by_one_fat: Size of one FAT in sectors.
        data_start_offset: Byte offset where the data region begins.
        cluster_size: Size of one cluster in bytes.

    Returns:
        A dictionary mapping file format names (e.g. ``"PNG"``, ``"PDF"``,
        ``"JPEG"``) to lists of absolute byte offsets where signatures were found.

    Raises:
        ValueError: If FAT or cluster data cannot be fully read/validated.
        OSError: If the image file cannot be opened or read.
    """
    free_clusters = get_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_occupied_by_one_fat,
    )

    results = {
        "PNG": [],
        "PDF": [],
        "JPEG": [],
    }

    prev_tail = b""
    prev_cluster_number = None
    overlap_size = max(len(sig) for sig in FILE_SIGNATURES.values())-1

    for cluster_number in free_clusters:
        cluster_data = read_cluster(
            image_path,
            cluster_number,
            data_start_offset,
            cluster_size
        )

        cluster_start_offset = get_cluster_offset(
            cluster_number, data_start_offset, cluster_size
        )

        if prev_cluster_number == cluster_number-1:
            combined_data = prev_tail + cluster_data
            combined_start_offset = cluster_start_offset - len(prev_tail)
        else:
            combined_data = cluster_data
            combined_start_offset = cluster_start_offset

        signatures = scan(combined_data)

        for file_format, offsets in signatures.items():
            signature_length = len(FILE_SIGNATURES[file_format])

            for offset in offsets:
                absolute_offset = combined_start_offset + offset

                if absolute_offset >= cluster_start_offset or absolute_offset + signature_length > cluster_start_offset:
                    results[file_format].append(absolute_offset)

        prev_tail = cluster_data[-overlap_size:]
        prev_cluster_number = cluster_number

    return results



if __name__ == "__main__":
    bytes_per_sector, cluster_size, data_start_offset, root_dir_first_cluster_number, reserved_sector_count, sectors_per_cluster, number_of_fats, sectors_occupied_by_one_fat, total_sectors = parse_boot_sector(ROOT_DIR / "test_data" / "disk.img")

    for i in range(2,5):
        print(f"Cluster {i}: {get_cluster_offset(i, data_start_offset, cluster_size)}")

    fat_start_offset = get_fat_start_offset(reserved_sector_count, bytes_per_sector)
    image_path = ROOT_DIR / "test_data" / "disk.img"

    total_clusters = get_total_clusters(
        total_sectors,
        sectors_per_cluster,
        reserved_sector_count,
        number_of_fats,
        sectors_occupied_by_one_fat
    )

    fat_capacity = validate_fat_capacity(
        total_clusters,
        bytes_per_sector,
        sectors_occupied_by_one_fat
    )

    print("FAT entry capacity:", fat_capacity)

    print("Total clusters:", total_clusters)

    first_offset, last_offset = validate_cluster_offsets(
        image_path,
        total_clusters,
        data_start_offset,
        cluster_size
    )

    print("First cluster offset:", first_offset)
    print("Last cluster offset:", last_offset)
    print("Disk image size:", Path(image_path).stat().st_size)

    start = time.perf_counter()
    optimized_free_clusters = get_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_occupied_by_one_fat
    )
    new_time = time.perf_counter() - start

    print("Optimized implementation:", new_time) # Old time was 8,093s

    result = search_free_clusters(
        image_path,
        total_clusters,
        fat_start_offset,
        bytes_per_sector,
        sectors_occupied_by_one_fat,
        data_start_offset,
        cluster_size
    )
    print(result)
    print(scan_file(image_path))
