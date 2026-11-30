from pathlib import Path
from pyfatfs.PyFat import PyFat
from pyfatfs.PyFatFS import PyFatFS

def create_disk_image(file_path, size_mib=64):
    if type(size_mib) != int or size_mib <= 0:
        raise ValueError("The size of disk image is invalid")

    disk_size = size_mib * 1048576 # MiB -> Byte : 1MiB = 1048576
    with open(file_path, "wb") as f:
        f.truncate(disk_size)

def format_disk_image(file_path):
    disk_size = Path(file_path).stat().st_size

    fat32 = PyFat()
    fat32.mkfs(filename=file_path,
               fat_type=PyFat.FAT_TYPE_FAT32,
               size=disk_size,
               sector_size=512,
               number_of_fats=2,
               label="TESTDISK")

    fat32.close()

def copy_files_to_image(image_path, source_directory):
    fs = PyFatFS(str(image_path))
    source_directory = Path(source_directory)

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
    fs.close()



if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    create_disk_image(project_root / "test_data" / "disk.img")

    format_disk_image(project_root / "test_data" / "disk.img")

    copy_files_to_image(project_root / "test_data" / "disk.img", project_root / "test_data" / "originals")
