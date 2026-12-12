# Deleted-File-Recovery

A Python-based digital forensics project focused on recovering
deleted PNG, JPEG, and PDF files from FAT32 disk images.

## Current functionality

### File signature scanning
- Binary signature detection for PNG, JPEG, and PDF files.
- Detection and reporting of signature offsets.
- Memory-efficient chunk-based scanning.
- Detection of signatures across chunk boundaries.
- Prevention of duplicate signature detection.

### SHA-256 manifest generation
- SHA-256 hash calculation for binary files.
- JSON manifest generation containing original file names, file sizes, and SHA-256 hashes.
- Manifest used as a reference for evaluating recovery accuracy.

### FAT32 disk image generation
- Creation of FAT32 disk images for controlled testing.
- Copying test files to generated disk images.
- Preparation of test data for deleted-file recovery experiments.

### FAT32 metadata parsing
- Reading and parsing FAT32 boot sector metadata.
- Calculation of data region offsets and cluster positions.
- Reading individual FAT entries.
- Detection of free clusters.
- Validation of FAT table capacity and cluster boundaries.
- Optimized FAT table reading to improve free-cluster detection performance.

# Usage

## Binary signature scanner

Run the scanner:

    python main.py

Enter the path to a binary file when prompted.

## Test data manifest

Place the original test files in the test_data/originals/ directory (some are already provided).

Run the manifest generation script from the project root:

    python -m scripts.generate_manifest

The generated manifest is saved to test_data/manifest.json and will be used to evaluate file recovery accuracy.

## Generate a FAT32 disk image
Run:
    
    python -m scripts.generate_disk_image

## Tests

Run the automated tests:

    python -m pytest

## Project status

Work in progress. 

### Planned functionality:
- Recovery of deleted files
- File format specific validation:
  - PNG chunk CRC32 verification.
  - JPEG segment parsing and validation
  - PDF  handling of incremental updates and multiple EOF markers.
- Basic reconstruction of fragmented files
- Recovery accuracy evaluation using SHA256
- Comparison with PhotoRec
- Tkinter graphical user interface