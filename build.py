#!/usr/bin/env python3
"""Build script to package the add-on as a .ankiaddon file."""

import os
import sys
import zipfile
import json

# Files/directories to include in the package
INCLUDE_ROOT = [
    "__init__.py",
    "config.json",
    "manifest.json",
    "preferences.py",
    "search_engine.py",
    "search_index.py",
    "search_modal.py",
    "utils.py",
    "README.md",
]

# Files/directories to exclude
EXCLUDE = {"__pycache__", ".git", ".gitignore", "build.py", ".DS_Store", "*.ankiaddon"}


def _should_exclude(name: str) -> bool:
    for pattern in EXCLUDE:
        if pattern.startswith("*") and name.endswith(pattern[1:]):
            return True
        if name == pattern or name.startswith(pattern + "/"):
            return True
    return False


def build_ankiaddon(output_dir: str = None) -> str:
    """Build the .ankiaddon package."""
    addon_dir = os.path.dirname(os.path.abspath(__file__))

    # Read manifest to get package name
    manifest_path = os.path.join(addon_dir, "manifest.json")
    with open(manifest_path, "r") as f:
        manifest = json.load(f)

    package_name = manifest.get("package", "addon")
    version = manifest.get("version", "1.0.0")

    if output_dir is None:
        output_dir = addon_dir

    output_file = os.path.join(output_dir, f"{package_name}-{version}.ankiaddon")

    # Remove existing file
    if os.path.exists(output_file):
        os.remove(output_file)

    with zipfile.ZipFile(output_file, "w", zipfile.ZIP_DEFLATED) as zf:
        # Add root-level files
        for filename in INCLUDE_ROOT:
            filepath = os.path.join(addon_dir, filename)
            if os.path.exists(filepath):
                zf.write(filepath, arcname=filename)
                print(f"  Added: {filename}")
            else:
                print(f"  WARNING: Missing file: {filename}")

        # Add libs/ directory recursively
        libs_dir = os.path.join(addon_dir, "libs")
        if os.path.exists(libs_dir):
            for root, dirs, files in os.walk(libs_dir):
                # Filter excluded dirs in-place
                dirs[:] = [d for d in dirs if not _should_exclude(d)]

                for filename in files:
                    if _should_exclude(filename):
                        continue
                    full_path = os.path.join(root, filename)
                    arcname = os.path.relpath(full_path, addon_dir)
                    zf.write(full_path, arcname=arcname)
            print(f"  Added: libs/ (bundled dependencies)")

    size_kb = os.path.getsize(output_file) / 1024
    print(f"\nBuilt: {output_file}")
    print(f"Size: {size_kb:.1f} KB")
    return output_file


if __name__ == "__main__":
    output_dir = sys.argv[1] if len(sys.argv) > 1 else None
    build_ankiaddon(output_dir)
