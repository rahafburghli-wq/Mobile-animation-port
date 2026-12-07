# Mobile Animation Port — Animated Mojang

This repository contains the Windows source and Windows x64 release supplied for the port, plus an **early Android/ARM64 port**. The Android project source is stored in `mobile-port-source.tar.gz` and is unpacked by the build workflow.

## What the first mobile build does

- Builds a native `arm64-v8a` LeviLauncher Android mod using the official Preloader Android SDK (`0.2.2`).
- Reuses the original 79-frame Mojang logo animation and the STUDIOS image; the packaging step crops and repacks the frames into an Android-safe 3264×1218 texture with gutters to prevent frame-edge bleed.
- Renders the logo/Studios intro as a short OpenGL ES 3 overlay at the EGL frame-presentation boundary.
- Adds a `Mojang Intro (Mobile)` module to the Android Mod Menu so the overlay can be disabled or replayed by toggling the module.
- Preserves the original notice and license files in the `.levipack` output.

The preview starts on the first EGL frame after the mod is enabled. It cannot cover the device/launcher splash screen or anything displayed before the Preloader mod is loaded. It does not intercept game input.

## Not ported in this first build

The Windows version's 3D cave renderer, title animation, camera transitions, original main-menu layout/background hooks, music hold, and startup audio are **not included yet**. They rely on Windows LeviLamina/Bedrock UI classes and render hooks, which are not part of the Android Preloader API. The mobile renderer is intentionally a separate GLES implementation; the Windows DLL is not reused.

## Build

A GitHub Actions workflow builds the Android `arm64-v8a` shared library and packages it as:

`Animated-Mojang-Mobile-arm64.levipack`

Run the workflow from **Actions → Build Android LeviPack → Run workflow**, or update `mobile-port-source.tar.gz`.

The workflow requires the original source archive at repository root:

`Animated-Mojang-1.1.0-mc26.60.zip`

The build currently targets Android API 24+ and `arm64-v8a`, and uses Preloader Android `0.2.2`. The source archive itself targets Minecraft Bedrock for Windows `1.26.60.05`; that Windows compatibility declaration does not prove that the mobile implementation is compatible with every Bedrock Android release.

## Safety/testing status

A GitHub Actions build is needed to validate the Android toolchain and package. Even after it builds, the `.levipack` still needs to be tested on a device with the matching LeviLauncher/Preloader and Minecraft versions. The first render hook touches the EGL/GLES presentation path, so this alpha must not be described as device-tested until it has actually been run in-game.

## Original files and attribution

The two supplied ZIP archives remain in the repository. The mobile package includes `NOTICE.md`, `COPYING.LESSER`, and `COPYING.txt` from the source project. Minecraft and Mojang assets remain the property of their respective owners; see the notice for asset provenance.
