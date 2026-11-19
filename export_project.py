
from pathlib import Path

# Project directory (the folder containing this script)
PROJECT_DIR = Path(__file__).resolve().parent

# Output file
OUTPUT_FILE = PROJECT_DIR / "complete_project.txt"

# File types to include. Include source and configuration files from app and rag_router.
INCLUDE_EXTENSIONS = {
    ".py", ".ipynb", ".js", ".jsx", ".ts", ".tsx",
    ".html", ".css", ".json", ".jsonl", ".yaml",
    ".yml", ".toml", ".md", ".txt",
    ".ini", ".cfg", ".conf", ".example", ".sql", ".sh",
    ".bat", ".ps1", ".srt", ".vtt", ".csv",
    ".env", ""
}

# Folders to ignore. Cache folders are excluded, but __pycache__/app is source.
EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    ".pytest_cache",
    ".mypy_cache",
    "rag_store",
    "chroma",
    "dist",
    "build"
}

with open(OUTPUT_FILE, "w", encoding="utf-8") as output:

    output.write("=" * 80 + "\n")
    output.write("COMPLETE PROJECT SOURCE CODE\n")
    output.write("=" * 80 + "\n\n")

    for file_path in sorted(PROJECT_DIR.rglob("*")):

        # Skip directories
        if not file_path.is_file():
            continue

        # Skip the output file itself
        if file_path == OUTPUT_FILE:
            continue

        # Skip generated cache folders, but keep __pycache__/app source files.
        if any(part in EXCLUDE_DIRS for part in file_path.parts):
            continue
        relative_parts = file_path.relative_to(PROJECT_DIR).parts
        if "__pycache__" in relative_parts:
            cache_index = relative_parts.index("__pycache__")
            if len(relative_parts) <= cache_index + 1 or relative_parts[cache_index + 1] != "app":
                continue

        # Include only selected file types
        if file_path.suffix.lower() not in INCLUDE_EXTENSIONS:
            continue

        # Relative path from project root
        relative_path = file_path.relative_to(PROJECT_DIR)

        try:
            content = file_path.read_text(encoding="utf-8")

        except (UnicodeDecodeError, OSError) as error:
            print(f"Skipped {relative_path}: {error}")
            continue

        # Write filename and its code
        output.write("\n\n")
        output.write("=" * 80 + "\n")
        output.write(f"FILE: {relative_path}\n")
        output.write("=" * 80 + "\n\n")

        output.write(content)
        output.write("\n")

        print(f"Added: {relative_path}")

print(f"\nExport completed: {OUTPUT_FILE}")
