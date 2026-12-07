# Mobile Animation Port — Animated Mojang

This repository contains the Windows source and Windows x64 release supplied for the port, plus an **early Android/ARM64 port**. The Android project source is stored in mobile-port-source.tar.gz and is unpacked by the build workflow.

## What this first mobile build does

- Builds a native arm64-v8a LeviLauncher Android mod using the Preloader API bundled with LeviLauncher Android v1.7.2.
- Reuses the original 79-frame Mojang logo animation and the STUDIOS image; the packaging step crops and repacks the frames into an Android-safe 3264×1218 texture with gutters to prevent frame-edge bleed.
- Renders the logo/Studios intro as a short OpenGL ES 3 overlay at the EGL frame-presentation boundary.
- Adds a Mojang Intro (Mobile) module to the Android Mod Menu so the overlay can be disabled or replayed by toggling the module.
- Preserves the original notice and license files in the .levipack output.

The preview starts on the first EGL frame after the mod is enabled. It cannot cover the device/launcher splash screen or anything displayed before the Preloader mod is loaded. It does not intercept game input.

## Not ported in this first build

The Windows version's 3D cave renderer, title animation, camera transitions, original main-menu layout/background hooks, music hold, and startup audio are **not included yet**. They rely on Windows LeviLamina/Bedrock UI classes and render hooks, which are not part of the Android Preloader API. The mobile renderer is intentionally a separate GLES implementation; the Windows DLL is not reused.

## Important crash diagnosis and fix

The first ARM64 package compiled successfully but crashed on LeviLauncher v1.7.2 while registering its Mod Menu module. The supplied tombstone identifies the failing function as `pl::modmenu::registerModule()`.

The cause was an ABI mismatch: the first build used the older Preloader Android 0.2.2 header, while LeviLauncher v1.7.2 bundles Preloader at commit `cc08b40a31471d3e2dedb267f5f17b28da2b0604`. Its `ModuleInfo` has an additional `onKeybind` callback member. The old header produced a smaller structure, so the newer Preloader read beyond the structure supplied by the mod.

**Do not use the first artifact from the December 7, 2026 run.** The current workflow applies a checked patch that pins Preloader to the exact commit bundled in LeviLauncher v1.7.2 before compiling. This is the ABI fix being tested by the next build.

## Build and verification

The first CI run proved that an ARM64 shared library and .levipack can be produced, but the crash above showed that compile success alone was not sufficient.

The updated workflow targets Android API 24+, arm64-v8a, Android NDK r27c (27.2.12479018), CMake 3.31.6, and the LeviLauncher v1.7.2 Preloader commit above. A replacement .levipack should only be used after the updated workflow succeeds and the package is tested in LeviLauncher on a device.

- [Draft pull request](https://github.com/rahafburghli-wq/Mobile-animation-port/pull/1)
- [Earlier build run (superseded; do not install)](https://github.com/rahafburghli-wq/Mobile-animation-port/actions/runs/47913819254)

The source archive itself targets Minecraft Bedrock for Windows 1.26.60.05; that Windows compatibility declaration does not prove that the mobile implementation is compatible with every Bedrock Android release.

## Safety/testing status

**ABI mismatch diagnosed; corrected build pending. Device testing still pending.** Keep this alpha separate from your working launcher setup. The first render hook touches the EGL/GLES presentation path, so if the corrected package still causes instability, disable/remove the mod and share the new tombstone.

## Original files and attribution

The two supplied ZIP archives remain in the repository. The mobile package includes NOTICE.md, COPYING.LESSER, and COPYING.txt from the source project. Minecraft and Mojang assets remain the property of their respective owners; see the notice for asset provenance.
