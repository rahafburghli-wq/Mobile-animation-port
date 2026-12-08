# Animated Mojang — Android animation port

This branch is an ARM64 Android/LeviLauncher port of substantial parts of the original Animated Mojang visual sequence. It is not the Windows DLL repackaged for Android: the Android module is compiled against the exact Preloader revision bundled by LeviLauncher 1.7.2.

## Android implementation

The mobile renderer reuses the original portable C++ scene/timing code and assets:

- the original 79-frame Mojang logo animation and STUDIOS fade;
- the original 3D cave mesh (32,698 source triangles) and baked cave texture atlas;
- the original 4-second cave camera flight and opening-card plane;
- animated lava UVs, fire/smoke particles and particle occlusion;
- the 69-frame Minecraft title animation;
- the original 4.066-second startup sound, converted from OGG to PCM WAV and played through Android OpenSL ES.

A dedicated OpenGL ES 3 renderer projects the original cave geometry and particles to the Android surface. It does not use a screenshot, a static fake cave, or the Windows x64 DLL. The source mesh, particle data, original art assets and converted audio are packaged in the LeviPack.

## Important Android limitations

The current Android Preloader interface used here does not expose the Windows build's panorama/background render callback or its screen-stack/UI-control hooks. The port therefore uses an EGL presentation hook as a compatibility fallback, with a JNI bridge to LeviLauncher's PreloaderInput state methods.

After the intro and camera flight, the cave remains as a translucent overlay while LeviLauncher reports a menu or pause screen. The renderer stops drawing when the in-world HUD is reported, so it does not intentionally paint over active gameplay. The overlay still runs after the game's UI draw; it is not a true background behind menu controls and may tint or dim them. The camera currently follows the main-menu view only. Automatic camera transitions for Worlds, Settings, Dressing Room, Realms and Marketplace are not yet integrated.

The Windows UI integration, true background replacement, page-stack detection and game-specific menu hooks are not complete. This branch is a substantial Android visual-sequence port, not feature parity with the Windows DLL.

The sequence starts when the module is enabled. Toggle it off to stop drawing; toggle it on again to replay it.

## Target/build

- LeviLauncher Android 1.7.2 / Preloader commit cc08b40a31471d3e2dedb267f5f17b28da2b0604.
- Android NDK, arm64-v8a, Android API 24+, OpenGL ES 3, OpenSL ES.
- The EGL hook is resolved from libEGL.so; Minecraft screen classes are not currently hooked.
- The original Windows source package identifies Windows Bedrock 1.26.60.05. That Windows version label is not a claim that the Android client uses the same binary or ABI.

## Validation

CI configures and compiles the ARM64 native mod, converts and packages the original startup sound, and validates the ELF architecture, LeviPack archive, PNGs, cave mesh, particles and WAV format. A successful CI build is not a substitute for testing the renderer in LeviLauncher on an actual Android device. The package must not be described as device-tested until the full sequence has been observed on hardware.

## Original files and attribution

The original source ZIP and Windows x64 release are retained in the repository as upstream reference material. The Android package includes the original notice and license files. Minecraft/Mojang art assets remain the property of their respective owners; see NOTICE.md.