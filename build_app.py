#!/usr/bin/env python3
"""
Build script to compile Florida Class 6A Football Analytics into a standalone desktop application.
Works on macOS (producing Florida6A.app and Florida6A-macOS.zip)
and Windows (producing Florida6A/ directory and Florida6A-Windows.zip).
"""

import os
import platform
import shutil
import subprocess
import sys
import zipfile


def build():
    print("=" * 64)
    print("BUILDING STANDALONE DESKTOP APPLICATION")
    print(f"OS: {platform.system()} ({platform.machine()})")
    print("=" * 64)

    # Clean prior builds
    for folder in ["build", "dist"]:
        if os.path.exists(folder):
            print(f"Cleaning {folder}/...")
            if platform.system() != "Windows":
                subprocess.call(["rm", "-rf", folder])
            else:
                shutil.rmtree(folder, ignore_errors=True)

    # Run PyInstaller with app.spec
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "app.spec"]
    print(f"Running: {' '.join(cmd)}")
    subprocess.check_call(cmd)

    os.makedirs("dist", exist_ok=True)
    system_name = platform.system()

    if system_name == "Darwin":
        zip_filename = "dist/Florida6A-macOS.zip"
        print(f"Packaging {zip_filename}...")
        subprocess.check_call([
            "ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
            "dist/Florida6A.app", zip_filename
        ])
        print(f"Successfully built macOS standalone app: {zip_filename}")

    elif system_name == "Windows":
        zip_filename = "dist/Florida6A-Windows.zip"
        print(f"Packaging {zip_filename}...")
        with zipfile.ZipFile(zip_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk("dist/Florida6A"):
                for file in files:
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, "dist")
                    zipf.write(full_path, rel_path)
        print(f"Successfully built Windows standalone app: {zip_filename}")

    else:
        zip_filename = "dist/Florida6A-Linux.zip"
        print(f"Packaging {zip_filename}...")
        with zipfile.ZipFile(zip_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk("dist/Florida6A"):
                for file in files:
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, "dist")
                    zipf.write(full_path, rel_path)
        print(f"Successfully built Linux standalone app: {zip_filename}")

    print("=" * 64)
    print("BUILD COMPLETE!")
    print(f"Deliverable artifact is located in dist/")
    print("=" * 64)


if __name__ == "__main__":
    build()
