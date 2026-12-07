#!/usr/bin/env python3
"""Align the bundled Preloader headers with LeviLauncher Android v1.7.2.

The first alpha was built against the older 0.2.2 tag. LeviLauncher v1.7.2
bundles Preloader at cc08b40a31471d3e2dedb267f5f17b28da2b0604. Its ModMenu
ModuleInfo has an additional onKeybind std::function member. Passing a struct
built with the older header across that ABI boundary caused registerModule()
to read beyond the caller's object.
"""
from pathlib import Path

cmake = Path("android-port/CMakeLists.txt")
text = cmake.read_text(encoding="utf-8")
old_pin = "    GIT_TAG 0.2.2\n    GIT_SHALLOW TRUE"
new_pin = (
    "    GIT_TAG cc08b40a31471d3e2dedb267f5f17b28da2b0604\n"
    "    GIT_SHALLOW FALSE"
)

if new_pin in text:
    print("Preloader already pinned to LeviLauncher v1.7.2")
elif old_pin in text:
    cmake.write_text(text.replace(old_pin, new_pin, 1), encoding="utf-8")
    print("Pinned Preloader to LeviLauncher v1.7.2 bundled revision")
else:
    raise SystemExit(
        "Unexpected Preloader pin in android-port/CMakeLists.txt; "
        "refusing to build with an unknown ABI"
    )

verified = cmake.read_text(encoding="utf-8")
if new_pin not in verified:
    raise SystemExit("Failed to verify the Preloader ABI pin")
