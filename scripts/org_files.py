# pip install python-magic-bin


import os
import csv
import json
import time
import shutil
import hashlib
import magic

from datetime import datetime

# ============================================================
# 1. CONFIGURATION - EDIT THESE PATHS
# ============================================================

SOURCE_DIR = r"D:\Recovered_Files"

DESTINATION_DIR = r"D:\Organized_Recovery"

# Processing batch size
BATCH_SIZE = 5000

# Set to True for a test run without moving files
DRY_RUN = True

# ============================================================
# 2. OUTPUT AND CHECKPOINT LOCATIONS
# ============================================================

os.makedirs(DESTINATION_DIR, exist_ok=True)

CHECKPOINT_DIR = os.path.join(
    DESTINATION_DIR, "_segregation_metadata"
)

os.makedirs(CHECKPOINT_DIR, exist_ok=True)

CHECKPOINT_FILE = os.path.join(
    CHECKPOINT_DIR, "segregation_checkpoint.json"
)

REPORT_FILE = os.path.join(
    CHECKPOINT_DIR, "segregation_report.csv"
)

ERROR_FILE = os.path.join(
    CHECKPOINT_DIR, "segregation_errors.csv"
)

# ============================================================
# 3. FILE TYPE CATEGORY MAPPING
# ============================================================

CATEGORY_MAP = {

    # Images
    "image/jpeg": "Images",
    "image/png": "Images",
    "image/gif": "Images",
    "image/bmp": "Images",
    "image/tiff": "Images",
    "image/webp": "Images",
    "image/svg+xml": "Images",

    # Documents
    "application/pdf": "Documents",
    "application/msword": "Documents",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Documents",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "Documents",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "Documents",
    "text/plain": "Documents",
    "text/csv": "Documents",
    "application/rtf": "Documents",

    # Videos
    "video/mp4": "Videos",
    "video/x-msvideo": "Videos",
    "video/x-matroska": "Videos",
    "video/quicktime": "Videos",
    "video/webm": "Videos",

    # Audio
    "audio/mpeg": "Audio",
    "audio/wav": "Audio",
    "audio/flac": "Audio",
    "audio/ogg": "Audio",
    "audio/mp4": "Audio",

    # Archives
    "application/zip": "Archives",
    "application/x-rar": "Archives",
    "application/vnd.rar": "Archives",
    "application/x-7z-compressed": "Archives",
    "application/gzip": "Archives",
    "application/x-tar": "Archives",

    # Executables
    "application/x-dosexec": "Executables",
    "application/x-executable": "Executables",

    # Databases
    "application/x-sqlite3": "Databases",
}

# ============================================================
# 4. INITIALIZE FILE TYPE DETECTOR
# ============================================================

detector = magic.Magic(mime=True)

# ============================================================
# 5. CHECKPOINT FUNCTIONS
# ============================================================

def save_checkpoint(data):

    temp = CHECKPOINT_FILE + ".tmp"

    with open(temp, "w", encoding="utf-8") as f:

        json.dump(data, f, indent=4)

        f.flush()
        os.fsync(f.fileno())

    os.replace(temp, CHECKPOINT_FILE)


def load_checkpoint():

    if os.path.exists(CHECKPOINT_FILE):

        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:

            data = json.load(f)

        if data.get("source") != os.path.abspath(SOURCE_DIR):

            raise RuntimeError(
                "Source directory does not match checkpoint."
            )

        if data.get("dry_run") != DRY_RUN:

            raise RuntimeError(
                "DRY_RUN setting differs from saved checkpoint. "
                "Use the same setting or start a separate run."
            )

        return data

    return {
        "source": os.path.abspath(SOURCE_DIR),
        "dry_run": DRY_RUN,
        "last_path": None,
        "processed": 0,
        "moved": 0,
        "errors": 0,
        "batches": 0
    }


# ============================================================
# 6. DETERMINE CATEGORY
# ============================================================

def identify_category(filepath):

    mime_type = detector.from_file(filepath)

    category = CATEGORY_MAP.get(mime_type)

    if category is None:

        if mime_type.startswith("image/"):
            category = "Images"

        elif mime_type.startswith("video/"):
            category = "Videos"

        elif mime_type.startswith("audio/"):
            category = "Audio"

        elif mime_type.startswith("text/"):
            category = "Documents"

        else:
            category = "Other"

    return mime_type, category


# ============================================================
# 7. PREVENT FILENAME COLLISIONS
# ============================================================

def get_unique_destination(destination):

    if not os.path.exists(destination):
        return destination

    folder = os.path.dirname(destination)

    filename = os.path.basename(destination)

    name, extension = os.path.splitext(filename)

    counter = 1

    while True:

        new_name = f"{name}_duplicate_{counter}{extension}"

        new_path = os.path.join(folder, new_name)

        if not os.path.exists(new_path):
            return new_path

        counter += 1


# ============================================================
# 8. PROCESS INDIVIDUAL FILE
# ============================================================

def process_file(filepath):

    mime_type, category = identify_category(filepath)

    destination_folder = os.path.join(
        DESTINATION_DIR, category
    )

    destination_path = os.path.join(
        destination_folder,
        os.path.basename(filepath)
    )

    if DRY_RUN:

        return {
            "status": "DRY RUN",
            "mime": mime_type,
            "category": category,
            "destination": destination_path
        }

    os.makedirs(destination_folder, exist_ok=True)

    # Avoid moving a file onto itself
    if os.path.normcase(os.path.abspath(filepath)) == os.path.normcase(
        os.path.abspath(destination_path)
    ):

        return {
            "status": "ALREADY ORGANIZED",
            "mime": mime_type,
            "category": category,
            "destination": destination_path
        }

    destination_path = get_unique_destination(destination_path)

    # Move rather than copy
    shutil.move(filepath, destination_path)

    return {
        "status": "MOVED",
        "mime": mime_type,
        "category": category,
        "destination": destination_path
    }


# ============================================================
# 9. INITIALIZE CHECKPOINT
# ============================================================

checkpoint = load_checkpoint()

last_path = checkpoint["last_path"]

processed = checkpoint["processed"]

moved = checkpoint["moved"]

errors = checkpoint["errors"]

batch_number = checkpoint["batches"]

resume_found = last_path is None

batch = []

# ============================================================
# 10. INITIALIZE REPORTS
# ============================================================

report_exists = os.path.exists(REPORT_FILE)

report = open(
    REPORT_FILE,
    "a",
    newline="",
    encoding="utf-8"
)

report_writer = csv.writer(report)

if not report_exists:

    report_writer.writerow([
        "Original Path",
        "Destination Path",
        "MIME Type",
        "Category",
        "Status"
    ])

error_exists = os.path.exists(ERROR_FILE)

error_report = open(
    ERROR_FILE,
    "a",
    newline="",
    encoding="utf-8"
)

error_writer = csv.writer(error_report)

if not error_exists:

    error_writer.writerow([
        "File Path",
        "Error"
    ])

# ============================================================
# 11. PROCESS BATCH
# ============================================================

def process_batch(files):

    global processed, moved, errors, batch_number

    batch_number += 1

    for filepath in files:

        try:

            result = process_file(filepath)

            report_writer.writerow([
                filepath,
                result["destination"],
                result["mime"],
                result["category"],
                result["status"]
            ])

            if result["status"] == "MOVED":
                moved += 1

            processed += 1

        except Exception as error:

            errors += 1

            error_writer.writerow([
                filepath,
                str(error)
            ])

            processed += 1

    report.flush()
    error_report.flush()

    os.fsync(report.fileno())
    os.fsync(error_report.fileno())

    checkpoint.update({
        "last_path": files[-1],
        "processed": processed,
        "moved": moved,
        "errors": errors,
        "batches": batch_number
    })

    save_checkpoint(checkpoint)

    print(
        f"Batch {batch_number:,} completed | "
        f"Processed: {processed:,} | "
        f"Moved: {moved:,} | "
        f"Errors: {errors:,}"
    )


# ============================================================
# 12. START SCANNING
# ============================================================

start_time = time.time()

print("\n===================================")
print("AUTOMATIC FILE SEGREGATION")
print("===================================")

print("Source:", SOURCE_DIR)

print("Destination:", DESTINATION_DIR)

print("Dry run:", DRY_RUN)

print("Batch size:", BATCH_SIZE)

if last_path:
    print("Existing checkpoint found. Resuming...")

try:

    for root, dirs, files in os.walk(SOURCE_DIR):

        dirs.sort()
        files.sort()

        for filename in files:

            filepath = os.path.normcase(
                os.path.abspath(
                    os.path.join(root, filename)
                )
            )

            # Ignore previous processing
            if not resume_found:

                if filepath == os.path.normcase(
                    os.path.abspath(last_path)
                ):

                    resume_found = True

                continue

            # Do not process the output metadata files
            if os.path.commonpath([
                os.path.abspath(filepath),
                os.path.abspath(CHECKPOINT_DIR)
            ]) == os.path.abspath(CHECKPOINT_DIR):

                continue

            batch.append(filepath)

            if len(batch) >= BATCH_SIZE:

                process_batch(batch)

                batch.clear()

    if not resume_found:

        raise RuntimeError(
            "Checkpoint position was not found. "
            "Stopped to prevent duplicate processing."
        )

    if batch:

        process_batch(batch)

        batch.clear()

except KeyboardInterrupt:

    print("\nProcessing interrupted.")

    print("Previously completed batches are saved.")

finally:

    report.close()
    error_report.close()

# ============================================================
# 13. FINAL STATUS
# ============================================================

elapsed = time.time() - start_time

print("\n===================================")
print("SEGREGATION STATUS")
print("===================================")

print("Processed:", f"{processed:,}")

print("Moved:", f"{moved:,}")

print("Errors:", f"{errors:,}")

print("Batches:", f"{batch_number:,}")

print(f"Time: {elapsed / 60:.2f} minutes")

print("Report:", REPORT_FILE)

print("Error report:", ERROR_FILE)

print("Checkpoint:", CHECKPOINT_FILE)
