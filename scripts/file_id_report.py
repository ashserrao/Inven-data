# can I do this that I use the identification script generate the report by batch and second script runs only for the files that are in the generated report so that the scripts work in a flow  also in the first script for identifying the file types could you also add the code to check for courrputed files and list them down as well in the analysis folder in a different csv file?

# pip install python-magic-bin


RECOVERED_DIR = r"" # file_path D:\Recovered_Files


import os
import csv
import json
import glob
import time
import magic

from collections import Counter

# ============================================================
# 1. USER CONFIGURATION
# ============================================================

# Original recovered files directory
SOURCE_DIR = r"D:\Recovered_Files"

# Separate location for all analysis reports
OUTPUT_DIR = r"E:\Recovery_Analysis"

# Number of files per batch
BATCH_SIZE = 5000

# ============================================================
# 2. OUTPUT FILE CONFIGURATION
# ============================================================

BATCH_DIR = os.path.join(OUTPUT_DIR, "Batch_Reports")

CHECKPOINT_FILE = os.path.join(
    OUTPUT_DIR, "checkpoint.json"
)

MASTER_REPORT = os.path.join(
    OUTPUT_DIR, "recovered_file_report.csv"
)

SUMMARY_REPORT = os.path.join(
    OUTPUT_DIR, "file_type_summary.csv"
)

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(BATCH_DIR, exist_ok=True)

# ============================================================
# 3. INITIALIZE FILE TYPE DETECTOR
# ============================================================

detector = magic.Magic(mime=False)

# ============================================================
# 4. CHECKPOINT FUNCTIONS
# ============================================================

def save_checkpoint(data):

    temp_file = CHECKPOINT_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as f:

        json.dump(data, f, indent=4)
        f.flush()
        os.fsync(f.fileno())

    os.replace(temp_file, CHECKPOINT_FILE)


def load_checkpoint():

    if os.path.exists(CHECKPOINT_FILE):

        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:

            data = json.load(f)

        if data.get("source_dir") != os.path.normcase(
            os.path.abspath(SOURCE_DIR)
        ):
            raise RuntimeError(
                "Source directory differs from saved checkpoint."
            )

        return data

    return {
        "source_dir": os.path.normcase(
            os.path.abspath(SOURCE_DIR)
        ),
        "last_path": None,
        "batch_number": 0,
        "total_processed": 0,
        "total_errors": 0
    }


# ============================================================
# 5. PROCESS ONE BATCH
# ============================================================

def process_batch(batch, batch_number):

    batch_file = os.path.join(
        BATCH_DIR,
        f"batch_{batch_number:06d}.csv"
    )

    temp_file = batch_file + ".tmp"

    errors = 0

    with open(
        temp_file,
        "w",
        newline="",
        encoding="utf-8"
    ) as csvfile:

        writer = csv.writer(csvfile)

        writer.writerow([
            "Filename",
            "File Path",
            "Extension",
            "Detected File Type",
            "Size (Bytes)",
            "Batch Number",
            "Error"
        ])

        for filepath in batch:

            filename = os.path.basename(filepath)

            extension = os.path.splitext(filename)[1]

            try:

                file_size = os.path.getsize(filepath)

                detected_type = detector.from_file(filepath)

                error_message = ""

            except Exception as error:

                file_size = ""

                detected_type = "ERROR"

                error_message = str(error)

                errors += 1

            writer.writerow([
                filename,
                filepath,
                extension if extension else "No Extension",
                detected_type,
                file_size,
                batch_number,
                error_message
            ])

        csvfile.flush()
        os.fsync(csvfile.fileno())

    # Publish completed batch atomically
    os.replace(temp_file, batch_file)

    return errors


# ============================================================
# 6. LOAD PREVIOUS CHECKPOINT
# ============================================================

checkpoint = load_checkpoint()

last_path = checkpoint["last_path"]

batch_number = checkpoint["batch_number"]

total_processed = checkpoint["total_processed"]

total_errors = checkpoint["total_errors"]

# Normalized path comparison
last_path = (
    os.path.normcase(os.path.abspath(last_path))
    if last_path else None
)

resume_found = last_path is None

batch = []

start_time = time.time()

print("\n==========================================")
print("RECOVERED FILE ANALYSIS")
print("==========================================")

if last_path:

    print("Existing checkpoint detected.")
    print("Previously processed:", f"{total_processed:,}")
    print("Last completed batch:", batch_number)
    print("Resuming from saved position...\n")

else:

    print("Starting new scan...\n")


# ============================================================
# 7. RECURSIVE DETERMINISTIC FILE SCANNING
# ============================================================

for root, dirs, files in os.walk(SOURCE_DIR):

    # Maintain consistent directory traversal order
    dirs.sort()
    files.sort()

    for filename in files:

        filepath = os.path.normcase(
            os.path.abspath(os.path.join(root, filename))
        )

        # Skip files already processed
        if not resume_found:

            if filepath == last_path:

                resume_found = True

            continue

        batch.append(filepath)

        # Process each batch of 5,000
        if len(batch) >= BATCH_SIZE:

            batch_number += 1

            errors = process_batch(batch, batch_number)

            total_processed += len(batch)

            total_errors += errors

            # Save checkpoint ONLY after batch report
            # has been successfully written.
            checkpoint = {
                "source_dir": os.path.normcase(
                    os.path.abspath(SOURCE_DIR)
                ),
                "last_path": batch[-1],
                "batch_number": batch_number,
                "total_processed": total_processed,
                "total_errors": total_errors
            }

            save_checkpoint(checkpoint)

            print(
                f"Batch {batch_number:,} completed | "
                f"Processed: {total_processed:,} | "
                f"Errors: {total_errors:,}"
            )

            batch.clear()


# ============================================================
# 8. VALIDATE RESUME POSITION
# ============================================================

if not resume_found:

    raise RuntimeError(
        "Saved checkpoint file was not found in the "
        "source directory. Processing stopped to avoid "
        "accidentally duplicating previous results."
    )


# ============================================================
# 9. PROCESS REMAINING FILES
# ============================================================

if batch:

    batch_number += 1

    errors = process_batch(batch, batch_number)

    total_processed += len(batch)

    total_errors += errors

    checkpoint = {
        "source_dir": os.path.normcase(
            os.path.abspath(SOURCE_DIR)
        ),
        "last_path": batch[-1],
        "batch_number": batch_number,
        "total_processed": total_processed,
        "total_errors": total_errors
    }

    save_checkpoint(checkpoint)

    print(
        f"Batch {batch_number:,} completed | "
        f"Processed: {total_processed:,} | "
        f"Errors: {total_errors:,}"
    )


# ============================================================
# 10. COMBINE BATCH REPORTS INTO MASTER CSV
# ============================================================

print("\nCombining batch reports...")

master_temp = MASTER_REPORT + ".tmp"

type_counts = Counter()

with open(
    master_temp,
    "w",
    newline="",
    encoding="utf-8"
) as master:

    writer = csv.writer(master)

    writer.writerow([
        "Filename",
        "File Path",
        "Extension",
        "Detected File Type",
        "Size (Bytes)",
        "Batch Number",
        "Error"
    ])

    for number in range(1, batch_number + 1):

        batch_file = os.path.join(
            BATCH_DIR,
            f"batch_{number:06d}.csv"
        )

        with open(
            batch_file,
            "r",
            newline="",
            encoding="utf-8"
        ) as source:

            reader = csv.reader(source)

            next(reader, None)

            for row in reader:

                writer.writerow(row)

                type_counts[row[3]] += 1

    master.flush()
    os.fsync(master.fileno())

os.replace(master_temp, MASTER_REPORT)


# ============================================================
# 11. GENERATE FILE TYPE SUMMARY
# ============================================================

summary_temp = SUMMARY_REPORT + ".tmp"

with open(
    summary_temp,
    "w",
    newline="",
    encoding="utf-8"
) as summary:

    writer = csv.writer(summary)

    writer.writerow([
        "Detected File Type",
        "Number of Files"
    ])

    for file_type, count in type_counts.most_common():

        writer.writerow([file_type, count])

    summary.flush()
    os.fsync(summary.fileno())

os.replace(summary_temp, SUMMARY_REPORT)


# ============================================================
# 12. FINAL REPORT
# ============================================================

elapsed = time.time() - start_time

print("\n==========================================")
print("ANALYSIS COMPLETED")
print("==========================================")

print(f"Total files processed: {total_processed:,}")
print(f"Total batches: {batch_number:,}")
print(f"Total errors: {total_errors:,}")

print(
    f"Unique detected file types: "
    f"{len(type_counts):,}"
)

print(
    f"Processing time this session: "
    f"{elapsed / 60:.2f} minutes"
)

print("\nREPORT LOCATIONS")

print("Master report:", MASTER_REPORT)

print("Summary report:", SUMMARY_REPORT)

print("Individual batches:", BATCH_DIR)

print("Checkpoint:", CHECKPOINT_FILE)

print("\nAll processing completed successfully.")
