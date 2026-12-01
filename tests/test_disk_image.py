import pytest
from pyfatfs.PyFatFS import PyFatFS

from scripts.generate_disk_image import (create_disk_image,
                                         format_disk_image,
                                         copy_files_to_image,
                                         delete_files_from_image,
                                         mark_deleted_files)

def test_create_disk_image(tmp_path):
    image_path = tmp_path / "disk.img"

    create_disk_image(image_path, size_mib=2)

    assert image_path.is_file()
    assert image_path.stat().st_size == 2*1048576

@pytest.mark.parametrize("size_mib", [0, -1, 1.5, "64", None, True])
def test_create_disk_image_invalid_size(tmp_path, size_mib):
    image_path = tmp_path / "disk.img"

    with pytest.raises(ValueError):
        create_disk_image(image_path, size_mib)

    assert not image_path.exists()

@pytest.fixture
def formatted_image(tmp_path):
    image_path = tmp_path / "disk.img"

    create_disk_image(image_path)
    format_disk_image(image_path)

    return image_path

def test_format_disk_image(formatted_image):
    with open(formatted_image, "rb") as f:
        boot_sector = f.read(512)

    assert int.from_bytes(boot_sector[11:13], "little") == 512
    assert boot_sector[16] == 2
    assert boot_sector[82:90] == b"FAT32   "
    assert boot_sector[510:512] == b"\x55\xaa"

    with PyFatFS(str(formatted_image)) as fs:
        assert fs.listdir("/") == []

def test_copy_files_to_image(formatted_image, tmp_path):
    source_dir = tmp_path / "originals"
    source_dir.mkdir()

    content = b"Test File Content" * 1000

    (source_dir / "test.bin").write_bytes(content)
    (source_dir / "sub_dir").mkdir()

    copy_files_to_image(formatted_image, source_dir)

    with PyFatFS(str(formatted_image)) as fs:
        assert fs.listdir("/") == ["test.bin"]

        with fs.openbin("test.bin", "rb") as f:
            assert f.read() == content

def test_delete_files_from_image(formatted_image, tmp_path):
    source_dir = tmp_path / "originals"
    source_dir.mkdir()

    (source_dir / "delete.bin").write_bytes(b"Delete me")
    (source_dir / "keep.bin").write_bytes(b"Keep me")

    copy_files_to_image(formatted_image, source_dir)

    delete_files_from_image(formatted_image, ["delete.bin"])

    with PyFatFS(str(formatted_image)) as fs:
        assert not fs.exists("delete.bin")
        assert fs.exists("keep.bin")

        with fs.openbin("keep.bin", "rb") as f:
            assert f.read() == b"Keep me"

def test_deleted_data_remains(formatted_image, tmp_path):
    source_directory = tmp_path / "originals"
    source_directory.mkdir()

    content = bytes(range(256)) * 20

    (source_directory / "test.bin").write_bytes(content)

    copy_files_to_image(formatted_image, source_directory)

    with open(formatted_image, "rb") as f:
        offset = f.read().find(content)

    assert offset != -1

    delete_files_from_image(formatted_image, ["test.bin"])

    with PyFatFS(str(formatted_image)) as fs:
        assert not fs.exists("test.bin")

    with open(formatted_image, "rb") as f:
        f.seek(offset)
        recovered_content = f.read(len(content))

    assert recovered_content == content

def test_mark_deleted_files():
    manifest = {
        "files": [
            {"filename": "test.jpg"},
            {"filename": "test.pdf"},
            {"filename": "test.png"}
        ]
    }

    mark_deleted_files(manifest, ["test.jpg", "test.png"])

    assert manifest == {
        "files": [
            {"filename": "test.jpg", "deleted": True},
            {"filename": "test.pdf", "deleted": False},
            {"filename": "test.png", "deleted": True},
        ]
    }
