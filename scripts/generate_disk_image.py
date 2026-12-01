from pathlib import Path
from pyfatfs.PyFat import PyFat
from pyfatfs.PyFatFS import PyFatFS
from scripts.generate_manifest import calculate_stream_sha256, save_manifest, generate_manifest
from scanner import scan_file

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def create_disk_image(file_path, size_mib=64):
    if type(size_mib) != int or size_mib <= 0:
        raise ValueError("The size of disk image is invalid")

    disk_size = size_mib * 1048576 # MiB -> Byte : 1MiB = 1048576
    with open(file_path, "wb") as f:
        f.truncate(disk_size)

def format_disk_image(file_path):
    disk_size = Path(file_path).stat().st_size
    fat32 = PyFat()

    try:
        fat32.mkfs(
            filename=file_path,
            fat_type=PyFat.FAT_TYPE_FAT32,
            size=disk_size,
            sector_size=512,
            number_of_fats=2,
            label="TESTDISK"
        )
    finally:
        fat32.close()

def copy_files_to_image(image_path, source_directory):
    source_directory = Path(source_directory)

    with PyFatFS(str(image_path)) as fs:
        for file in sorted(source_directory.iterdir()):
            if file.is_file():
                with open(file, "rb") as source:
                    with fs.openbin(file.name, "w") as destination:
                        while True:
                            chunk = source.read(4096)
                            if not chunk:
                                break
                            destination.write(chunk)

    # print(fs.listdir("/"))

def delete_files_from_image(image_path, filenames):
    with PyFatFS(str(image_path)) as fs:
        for filename in filenames:
            fs.remove(filename)

        # print(fs.listdir("/"))


def mark_deleted_files(manifest, filenames):
    for entry in manifest["files"]:
        entry["deleted"] = entry["filename"] in filenames



if __name__ == "__main__":
    image_path = PROJECT_ROOT / "test_data" / "disk.img"
    original_data_directory = PROJECT_ROOT / "test_data" / "originals"
    manifest_path = PROJECT_ROOT / "test_data" / "manifest.json"

    create_disk_image(image_path)

    format_disk_image(image_path)

    copy_files_to_image(image_path, original_data_directory)

    manifest = generate_manifest(original_data_directory)

    '''
    with PyFatFS(str(image_path)) as fs:
        for entry in manifest["files"]:
            with fs.openbin(entry["filename"], "rb") as f:
                print(f"{entry['filename']}: {entry['sha256'] == calculate_stream_sha256(f)} ")
    '''
    # signatures = scan_file(image_path)
    # print(f"Before deleting: {signatures}")

    filenames = ["test.png", "test.jpg"]

    delete_files_from_image(image_path, filenames)
    mark_deleted_files(manifest, filenames)
    save_manifest(manifest, manifest_path)

    # signatures = scan_file(image_path)
    # print(f"After deleting: {signatures}")