#!/usr/bin/env python3
"""Patch the portable Android renderer with native startup audio and a persistent cave backdrop."""

from pathlib import Path


def replace_once(path: Path, old: str, new: str, label: str) -> str:
    text = path.read_text(encoding="utf-8")
    if new in text:
        return text
    if old not in text:
        raise SystemExit(f"{label}: expected source anchor not found in {path}")
    text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    return text


root = Path("android-port")
scene = root / "src" / "SceneRenderer.cpp"
intro = root / "src" / "animation" / "MojangIntro.h"

android_mod = root / "src" / "AndroidMod.cpp"
replace_once(
    android_mod,
    '#include <android/log.h>\n',
    '#include <android/log.h>\n#include <jni.h>\n',
    "JNI screen-state bridge include",
)

screen_bridge = r'''class ScopedJniEnv {
public:
    explicit ScopedJniEnv(JavaVM* vm) : mVm(vm) {
        if (!mVm) return;
        const jint status = mVm->GetEnv(reinterpret_cast<void**>(&mEnv), JNI_VERSION_1_6);
        if (status == JNI_EDETACHED) {
            if (mVm->AttachCurrentThread(&mEnv, nullptr) == JNI_OK) mAttached = true;
            else mEnv = nullptr;
        } else if (status != JNI_OK) {
            mEnv = nullptr;
        }
    }
    ~ScopedJniEnv() {
        if (mAttached && mVm) mVm->DetachCurrentThread();
    }
    JNIEnv* get() const { return mEnv; }
private:
    JavaVM* mVm = nullptr;
    JNIEnv* mEnv = nullptr;
    bool mAttached = false;
};

class LauncherScreenState {
public:
    bool initialize(JavaVM* vm) {
        mVm = vm;
        ScopedJniEnv scope(mVm);
        JNIEnv* env = scope.get();
        if (!env) return false;
        jclass local = env->FindClass("org/levimc/launcher/preloader/PreloaderInput");
        if (!local || env->ExceptionCheck()) {
            env->ExceptionClear();
            return false;
        }
        mInputClass = static_cast<jclass>(env->NewGlobalRef(local));
        env->DeleteLocalRef(local);
        if (!mInputClass || env->ExceptionCheck()) {
            env->ExceptionClear();
            mInputClass = nullptr;
            return false;
        }
        mIsShowingMenu = env->GetStaticMethodID(mInputClass, "isShowingMenu", "()Z");
        mIsPauseMenuOpen = env->GetStaticMethodID(mInputClass, "isPauseMenuOpen", "()Z");
        mIsHudScreenOpen = env->GetStaticMethodID(mInputClass, "isHudScreenOpen", "()Z");
        if (!mIsShowingMenu || !mIsPauseMenuOpen || !mIsHudScreenOpen || env->ExceptionCheck()) {
            env->ExceptionClear();
            env->DeleteGlobalRef(mInputClass);
            mInputClass = nullptr;
            mIsShowingMenu = mIsPauseMenuOpen = mIsHudScreenOpen = nullptr;
            return false;
        }
        mInitialized = true;
        return true;
    }

    bool shouldRender(double nowMs) {
        // Poll at 10 Hz; the game state does not need a JNI query on every frame.
        if (mLastPoll >= 0.0 && nowMs - mLastPoll < 100.0) return mCachedVisible;
        mLastPoll = nowMs;
        if (!mInitialized || !mInputClass) {
            mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
            return mCachedVisible;
        }
        ScopedJniEnv scope(mVm);
        JNIEnv* env = scope.get();
        if (!env) {
            mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
            return mCachedVisible;
        }
        const bool showingMenu = env->CallStaticBooleanMethod(mInputClass, mIsShowingMenu) == JNI_TRUE;
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
            return mCachedVisible;
        }
        const bool pauseMenu = env->CallStaticBooleanMethod(mInputClass, mIsPauseMenuOpen) == JNI_TRUE;
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
            return mCachedVisible;
        }
        const bool hud = env->CallStaticBooleanMethod(mInputClass, mIsHudScreenOpen) == JNI_TRUE;
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
            return mCachedVisible;
        }
        if (showingMenu || pauseMenu) {
            mSeenMenu = true;
            mCachedVisible = true;
            return true;
        }
        if (hud) mSeenHud = true;
        // Once the first menu/HUD transition is seen, never draw over gameplay
        // or an in-between loading screen. A bounded startup fallback handles
        // devices whose runtime signature rules are missing or unavailable.
        mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
        return mCachedVisible;
    }

    void shutdown() {
        if (mInputClass && mVm) {
            ScopedJniEnv scope(mVm);
            if (JNIEnv* env = scope.get()) env->DeleteGlobalRef(mInputClass);
        }
        mInputClass = nullptr;
        mIsShowingMenu = mIsPauseMenuOpen = mIsHudScreenOpen = nullptr;
        mInitialized = false;
        mVm = nullptr;
        mSeenMenu = mSeenHud = false;
        mLastPoll = -1.0;
        mCachedVisible = true;
    }

private:
    JavaVM* mVm = nullptr;
    jclass mInputClass = nullptr;
    jmethodID mIsShowingMenu = nullptr;
    jmethodID mIsPauseMenuOpen = nullptr;
    jmethodID mIsHudScreenOpen = nullptr;
    bool mInitialized = false;
    bool mSeenMenu = false;
    bool mSeenHud = false;
    bool mCachedVisible = true;
    double mLastPoll = -1.0;
};

LauncherScreenState gScreenState;

'''
replace_once(
    android_mod,
    'EGLBoolean hookedEglSwapBuffers(EGLDisplay display, EGLSurface surface) {\n',
    screen_bridge + 'EGLBoolean hookedEglSwapBuffers(EGLDisplay display, EGLSurface surface) {\n',
    "Launcher menu visibility bridge",
)

replace_once(
    android_mod,
    '        const bool start = gReplayRequested.exchange(false, std::memory_order_acq_rel);\n'
    '        try {\n'
    '            gRenderer.render(display, surface, now, start);\n',
    '        if (gScreenState.shouldRender(now)) {\n'
    '            const bool start = gReplayRequested.exchange(false, std::memory_order_acq_rel);\n'
    '            try {\n'
    '                gRenderer.render(display, surface, now, start);\n',
    "gate EGL renderer to active menu",
)
replace_once(
    android_mod,
    '            gEnabled.store(false, std::memory_order_release);\n'
    '        }\n'
    '    }\n'
    '    return original(display, surface);\n',
    '                gEnabled.store(false, std::memory_order_release);\n'
    '            }\n'
    '        }\n'
    '    }\n'
    '    return original(display, surface);\n',
    "close menu visibility gate block",
)

replace_once(
    android_mod,
    '    bool load() {\n'
    '        const auto resources = mSelf.getResourceDir();\n',
    '    bool load() {\n'
    '        if (!gScreenState.initialize(mSelf.getJavaVM())) {\n'
    '            mSelf.getLogger().warn("Could not access LeviLauncher menu-state bridge; using a bounded startup-only fallback");\n'
    '        } else {\n'
    '            mSelf.getLogger().info("Connected to LeviLauncher menu/HUD state bridge");\n'
    '        }\n'
    '        const auto resources = mSelf.getResourceDir();\n',
    "initialize Launcher screen state",
)
replace_once(
    android_mod,
    '        removeSwapHook();\n'
    '        if (gEglHandle != nullptr) {\n',
    '        removeSwapHook();\n'
    '        gScreenState.shutdown();\n'
    '        if (gEglHandle != nullptr) {\n',
    "release Launcher screen state bridge",
)

cmake = root / "CMakeLists.txt"

# Keep the original portable 3D scene helper dependencies present.
replace_once(
    scene,
    '#include "SceneRenderer.hpp"\n',
    '#include "SceneRenderer.hpp"\n'
    '#include "scene/CaveModel.h"\n'
    '#include "scene/CaveOpeningBackdrop.h"\n'
    '#include "scene/CaveOcclusion.h"\n',
    "portable scene helper includes",
)

namespace_anchor = "} // namespace\n\nbool SceneRenderer::setAssets"
helper = """std::size_t caveBatchEnd(const std::vector<animated_mojang::scene::ProjectedTriangle>& triangles,
                          std::size_t begin) {
    constexpr std::size_t kBatchLimit = 2048;
    if (begin >= triangles.size()) return triangles.size();
    const std::size_t limit = std::min(begin + kBatchLimit, triangles.size());
    std::size_t end = begin + 1;
    // High texture bits encode lava animation and transparent sprites.
    while (end < limit &&
           (triangles[end].texture & 0xffffu) == (triangles[begin].texture & 0xffffu)) {
        ++end;
    }
    return end;
}

} // namespace

bool SceneRenderer::setAssets"""
scene_text = scene.read_text(encoding="utf-8")
if "std::size_t caveBatchEnd(" not in scene_text:
    if namespace_anchor not in scene_text:
        raise SystemExit("SceneRenderer.cpp cave batch helper insertion anchor missing")
    scene.write_text(scene_text.replace(namespace_anchor, helper, 1), encoding="utf-8")

replace_once(
    scene,
    '#include <android/log.h>\n',
    '#include <android/log.h>\n#include <SLES/OpenSLES.h>\n#include <SLES/OpenSLES_Android.h>\n',
    "OpenSL ES includes",
)
replace_once(
    scene,
    '#include <cstring>\n',
    '#include <cstring>\n#include <fstream>\n#include <vector>\n',
    "audio file includes",
)

audio_class = r'''class StartupAudio {
public:
    ~StartupAudio() { shutdown(); }

    bool load(const std::filesystem::path& path) {
        shutdown();
        std::ifstream input(path, std::ios::binary);
        if (!input) return false;
        input.seekg(0, std::ios::end);
        const auto length = input.tellg();
        if (length < 44 || length > static_cast<std::streamoff>(16 * 1024 * 1024)) return false;
        input.seekg(0, std::ios::beg);
        std::vector<std::uint8_t> wav(static_cast<std::size_t>(length));
        input.read(reinterpret_cast<char*>(wav.data()), static_cast<std::streamsize>(wav.size()));
        if (!input || std::memcmp(wav.data(), "RIFF", 4) != 0 ||
            std::memcmp(wav.data() + 8, "WAVE", 4) != 0) return false;

        const auto u16 = [&wav](std::size_t at) -> std::uint16_t {
            return static_cast<std::uint16_t>(wav[at] | (static_cast<std::uint16_t>(wav[at + 1]) << 8));
        };
        const auto u32 = [&wav](std::size_t at) -> std::uint32_t {
            return static_cast<std::uint32_t>(wav[at]) |
                (static_cast<std::uint32_t>(wav[at + 1]) << 8) |
                (static_cast<std::uint32_t>(wav[at + 2]) << 16) |
                (static_cast<std::uint32_t>(wav[at + 3]) << 24);
        };

        bool haveFormat = false, haveData = false;
        std::uint16_t format = 0, channels = 0, bits = 0;
        std::uint32_t sampleRate = 0;
        std::size_t dataOffset = 0, dataLength = 0;
        for (std::size_t offset = 12; offset + 8 <= wav.size();) {
            const std::uint32_t chunkLength = u32(offset + 4);
            const std::size_t payload = offset + 8;
            if (chunkLength > wav.size() - payload) return false;
            if (std::memcmp(wav.data() + offset, "fmt ", 4) == 0) {
                if (chunkLength < 16) return false;
                format = u16(payload);
                channels = u16(payload + 2);
                sampleRate = u32(payload + 4);
                bits = u16(payload + 14);
                haveFormat = true;
            } else if (std::memcmp(wav.data() + offset, "data", 4) == 0) {
                dataOffset = payload;
                dataLength = chunkLength;
                haveData = true;
            }
            offset = payload + chunkLength + (chunkLength & 1u);
        }
        if (!haveFormat || !haveData || format != 1 || channels != 2 ||
            sampleRate != 44100 || bits != 16 || dataLength == 0 ||
            (dataLength & 3u) != 0) return false;
        mPcm.assign(wav.begin() + static_cast<std::ptrdiff_t>(dataOffset),
                    wav.begin() + static_cast<std::ptrdiff_t>(dataOffset + dataLength));

        if (slCreateEngine(&mEngineObject, 0, nullptr, 0, nullptr, nullptr) != SL_RESULT_SUCCESS) {
            shutdown(); return false;
        }
        if ((*mEngineObject)->Realize(mEngineObject, SL_BOOLEAN_FALSE) != SL_RESULT_SUCCESS ||
            (*mEngineObject)->GetInterface(mEngineObject, SL_IID_ENGINE, &mEngine) != SL_RESULT_SUCCESS) {
            shutdown(); return false;
        }
        if ((*mEngine)->CreateOutputMix(mEngine, &mOutputMixObject, 0, nullptr, nullptr) != SL_RESULT_SUCCESS ||
            (*mOutputMixObject)->Realize(mOutputMixObject, SL_BOOLEAN_FALSE) != SL_RESULT_SUCCESS) {
            shutdown(); return false;
        }

        SLDataLocator_AndroidSimpleBufferQueue queueLocator{SL_DATALOCATOR_ANDROIDSIMPLEBUFFERQUEUE, 1};
        SLDataFormat_PCM pcmFormat{
            SL_DATAFORMAT_PCM, 2, SL_SAMPLINGRATE_44_1,
            SL_PCMSAMPLEFORMAT_FIXED_16, SL_PCMSAMPLEFORMAT_FIXED_16,
            SL_SPEAKER_FRONT_LEFT | SL_SPEAKER_FRONT_RIGHT, SL_BYTEORDER_LITTLEENDIAN
        };
        SLDataSource source{&queueLocator, &pcmFormat};
        SLDataLocator_OutputMix outputLocator{SL_DATALOCATOR_OUTPUTMIX, mOutputMixObject};
        SLDataSink sink{&outputLocator, nullptr};
        const SLInterfaceID ids[] = {SL_IID_ANDROIDSIMPLEBUFFERQUEUE};
        const SLboolean required[] = {SL_BOOLEAN_TRUE};
        if ((*mEngine)->CreateAudioPlayer(mEngine, &mPlayerObject, &source, &sink,
                                          1, ids, required) != SL_RESULT_SUCCESS ||
            (*mPlayerObject)->Realize(mPlayerObject, SL_BOOLEAN_FALSE) != SL_RESULT_SUCCESS ||
            (*mPlayerObject)->GetInterface(mPlayerObject, SL_IID_PLAY, &mPlay) != SL_RESULT_SUCCESS ||
            (*mPlayerObject)->GetInterface(mPlayerObject, SL_IID_ANDROIDSIMPLEBUFFERQUEUE,
                                            &mQueue) != SL_RESULT_SUCCESS) {
            shutdown(); return false;
        }
        mReady = true;
        return true;
    }

    bool ready() const { return mReady; }

    bool play() {
        if (!mReady || mPcm.empty() || mPcm.size() > 0xffffffffu) return false;
        if ((*mPlay)->SetPlayState(mPlay, SL_PLAYSTATE_STOPPED) != SL_RESULT_SUCCESS) return false;
        if ((*mQueue)->Clear(mQueue) != SL_RESULT_SUCCESS) return false;
        if ((*mQueue)->Enqueue(mQueue, mPcm.data(), static_cast<SLuint32>(mPcm.size())) != SL_RESULT_SUCCESS)
            return false;
        return (*mPlay)->SetPlayState(mPlay, SL_PLAYSTATE_PLAYING) == SL_RESULT_SUCCESS;
    }

    void shutdown() {
        mReady = false;
        if (mPlayerObject) { (*mPlayerObject)->Destroy(mPlayerObject); mPlayerObject = nullptr; }
        mPlay = nullptr;
        mQueue = nullptr;
        if (mOutputMixObject) { (*mOutputMixObject)->Destroy(mOutputMixObject); mOutputMixObject = nullptr; }
        if (mEngineObject) { (*mEngineObject)->Destroy(mEngineObject); mEngineObject = nullptr; }
        mEngine = nullptr;
        mPcm.clear();
    }

private:
    SLObjectItf mEngineObject = nullptr;
    SLEngineItf mEngine = nullptr;
    SLObjectItf mOutputMixObject = nullptr;
    SLObjectItf mPlayerObject = nullptr;
    SLPlayItf mPlay = nullptr;
    SLAndroidSimpleBufferQueueItf mQueue = nullptr;
    std::vector<std::uint8_t> mPcm;
    bool mReady = false;
};

StartupAudio gStartupAudio;

'''
replace_once(scene, 'struct GlState {\n', audio_class + 'struct GlState {\n', "startup audio player")

replace_once(
    scene,
    '        mParticles.load(resourceDirectory / "data" / "normal_cave.particles");\n',
    '        mParticles.load(resourceDirectory / "data" / "normal_cave.particles");\n'
    '        if (!gStartupAudio.load(resourceDirectory / "audio" / "startup.wav")) {\n'
    '            __android_log_print(ANDROID_LOG_WARN, kLogTag, "Startup audio is unavailable; continuing silently");\n'
    '        }\n',
    "load startup sound",
)
replace_once(
    scene,
    '    mIntro = animated_mojang::MojangIntro(\n'
    '        false, 350.0, animated_mojang::IntroTiming::studiosEndMs + 300.0, true);\n',
    '    mIntro = animated_mojang::MojangIntro(\n'
    '        gStartupAudio.ready(), animated_mojang::IntroTiming::soundDelayMs,\n'
    '        gStartupAudio.ready() ? animated_mojang::IntroTiming::totalMs\n'
    '                              : animated_mojang::IntroTiming::studiosEndMs + 300.0, true);\n',
    "enable original sound timing",
)
replace_once(
    scene,
    '        const auto introFrame = mIntro.update(nowMs);\n',
    '        const auto introFrame = mIntro.update(nowMs);\n'
    '        if (introFrame.requestSound) {\n'
    '            if (gStartupAudio.play()) mIntro.soundResult(nowMs, true);\n'
    '            else mIntro.soundUnavailable();\n'
    '        }\n',
    "trigger original startup sound",
)
replace_once(
    scene,
    '            sceneAlpha = 1.0f - animated_mojang::Timeline::unit(\n'
    '                (nowMs - mFinishedAt) / kSceneFadeOutMs);\n',
    '            const float fade = animated_mojang::Timeline::unit(\n'
    '                (nowMs - mFinishedAt) / kSceneFadeOutMs);\n'
    '            sceneAlpha = 1.0f - 0.58f * fade; // retain a 42% cave backdrop under the menu UI\n',
    "retain cave after intro",
)

scene_text = scene.read_text(encoding="utf-8")
terminal_fade = (
    '        if (frame.phase == animated_mojang::Phase::MenuIdle && sceneAlpha <= 0.001f) {\n'
    '            mDone = true;\n'
    '            mBaseTriangles.clear();\n'
    '            mDrawTriangles.clear();\n'
    '        }\n'
)
scene_text = scene_text.replace(terminal_fade, "", 1)
scene_text = scene_text.replace(
    '    if (mFlightStartedAt >= 0.0 && !mDone) {',
    '    if (mFlightStartedAt >= 0.0) {',
    1,
)
scene.write_text(scene_text, encoding="utf-8")

replace_once(
    intro,
    '    void soundResult(double nowMs, bool started) {\n',
    '    void soundUnavailable() {\n'
    '        mSoundReleased = true;\n'
    '        mWithSound = false;\n'
    '    }\n\n'
    '    void soundResult(double nowMs, bool started) {\n',
    "allow silent fallback when audio init fails",
)
replace_once(
    cmake,
    'find_library(ANDROID_DL_LIB dl REQUIRED)\n',
    'find_library(ANDROID_DL_LIB dl REQUIRED)\n'
    'find_library(ANDROID_OPENSL_LIB OpenSLES REQUIRED)\n',
    "OpenSL library",
)

# Use an explicit dollar sign so this script can be stored in a template safely.
dollar = chr(36)
replace_once(
    cmake,
    f'    {dollar}{{ANDROID_DL_LIB}}\n',
    f'    {dollar}{{ANDROID_DL_LIB}}\n    {dollar}{{ANDROID_OPENSL_LIB}}\n',
    "link OpenSL library",
)

# Extend the packager to convert the original OGG sound to bounded PCM WAV.
packager = Path("tools") / "package_levipack.py"
replace_once(
    packager,
    'import shutil\nimport sys\nimport zipfile\n',
    'import shutil\nimport subprocess\nimport sys\nimport tempfile\nimport zipfile\n',
    "packager audio imports",
)
replace_once(
    packager,
    '    data_dir = resources / "data"\n    for directory in (intro_dir, cave_dir, title_dir, data_dir):\n',
    '    data_dir = resources / "data"\n    audio_dir = resources / "audio"\n    for directory in (intro_dir, cave_dir, title_dir, data_dir, audio_dir):\n',
    "packager audio output directory",
)
replace_once(
    packager,
    '        title_atlas.save(title_dir / "title_animation.png", format="PNG", optimize=True)\n\n        for suffix, destination in (\n',
    '        title_atlas.save(title_dir / "title_animation.png", format="PNG", optimize=True)\n\n'
    '        # Convert the original startup sound to PCM for Android OpenSL ES playback.\n'
    '        sound_member = find_member(source, "resources/sounds/animated_mojang/startup.ogg")\n'
    '        with tempfile.TemporaryDirectory(prefix="mojang-audio-") as temp_dir:\n'
    '            ogg_path = Path(temp_dir) / "startup.ogg"\n'
    '            wav_path = audio_dir / "startup.wav"\n'
    '            with source.open(sound_member) as src, ogg_path.open("wb") as dst:\n'
    '                shutil.copyfileobj(src, dst)\n'
    '            subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",\n'
    '                "-i", str(ogg_path), "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le",\n'
    '                "-f", "wav", str(wav_path)], check=True)\n'
    '            if not wav_path.is_file() or wav_path.stat().st_size < 44:\n'
    '                raise RuntimeError("Could not convert original Mojang startup audio to PCM WAV")\n\n'
    '        for suffix, destination in (\n',
    "packager audio conversion",
)
replace_once(
    packager,
    '        "resources/title/title_animation.png",\n        "resources/data/normal_cave.mesh",\n',
    '        "resources/title/title_animation.png",\n        "resources/audio/startup.wav",\n        "resources/data/normal_cave.mesh",\n',
    "packager audio requirement",
)
replace_once(
    packager,
    '                image.verify()\n\n    print(f"Created {archive_path} ({archive_path.stat().st_size} bytes)")\n',
    '                image.verify()\n'
    '        with check.open("resources/audio/startup.wav") as stream:\n'
    '            header = stream.read(44)\n'
    '            if header[:4] != b"RIFF" or header[8:12] != b"WAVE":\n'
    '                raise RuntimeError("Startup audio is not a valid WAV file")\n'
    '            if int.from_bytes(header[22:24], "little") != 2 or int.from_bytes(header[24:28], "little") != 44100 or int.from_bytes(header[34:36], "little") != 16:\n'
    '                raise RuntimeError("Startup audio must be 44.1 kHz stereo PCM16")\n\n'
    '    print(f"Created {archive_path} ({archive_path.stat().st_size} bytes)")\n',
    "packager audio validation",
)

print("Patched Android renderer with native startup audio and persistent translucent cave backdrop")
