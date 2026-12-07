# Animated Mojang — Android animation port

This branch contains a native ARM64 LeviLauncher port of the original Animated Mojang visual sequence. It is not the Windows DLL repackaged for Android: the Android mod is compiled separately against the exact Preloader revision bundled by LeviLauncher 1.7.2.

## Android implementation

The mobile renderer reuses the original portable C++ scene/timing code and source data:

- the original 79-frame Mojang logo animation and STUDIOS fade;
- the original 3D cave mesh (32,698 source triangles) and baked cave texture atlas;
- the original 4-second cave camera flight and opening-card plane;
- animated lava UVs, fire/smoke particles and the original particle occlusion data;
- the 69-frame Minecraft title animation.

A dedicated OpenGL ES 3 renderer projects the original cave geometry and particles to the Android surface. It does not use a screenshot, a static fake cave, or the Windows x64 DLL. The source mesh, particle file and assets are packaged in the `.levipack` and loaded by the native ARM64 module.

## Important Android limitation

The Android Preloader interface used here provides native module lifecycle, hooks and Mod Menu APIs, but it does not expose the Windows build's panorama/background render callback or its screen-stack/UI-control hooks. The current Android implementation therefore plays the genuine Mojang intro and cave/title fly-through as a temporary full-screen EGL presentation sequence, then fades it away to reveal the normal game menu. It does **not** leave the cave behind live menu buttons, replace OreUI/JSON menu backgrounds, or animate camera views when the user opens Worlds/Settings/Marketplace. Claiming those Windows features are ported would be inaccurate.

The sequence is started when the module is enabled. Toggle the module off to stop it; toggle it on again to replay it. Because EGL presentation occurs after the game's UI draw, the overlay does not block Android touch input; taps during the sequence can still reach the underlying menu.

Startup audio is not included in this Android build. The Windows sound engine and Bedrock audio hooks are not portable through the current Android Preloader API.

## Target/build

- LeviLauncher Android 1.7.2 / Preloader commit `cc08b40a31471d3e2dedb267f5f17b28da2b0604`.
- Android NDK, `arm64-v8a`, Android API 24+, OpenGL ES 3.
- Minecraft game symbols are not hooked by this implementation; the EGL hook is resolved from `libEGL.so`.
- The original Windows source package identifies Windows Bedrock 1.26.60.05. That Windows version label is not a claim that the Android client uses the same binary or ABI.

## Validation

The CI workflow configures and compiles the ARM64 native mod, packages the original scene assets and verifies the `.levipack` archive and its PNG/mesh/particle entries. A successful CI build is not a substitute for testing the renderer on an actual Android device. The package must not be described as device-tested until the full sequence has been observed in LeviLauncher on hardware.

## Original files and attribution

The original source ZIP and Windows x64 release are retained in the repository as upstream reference material. The Android package includes the original notice and license files. Minecraft/Mojang art assets remain the property of their respective owners; see `NOTICE.md`.
