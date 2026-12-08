#!/usr/bin/env python3
"""Start the intro only on a valid Minecraft EGL surface and stop idle GPU work."""

from pathlib import Path

def replace_once(path: Path, old: str, new: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor in {path}, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

root = Path("android-port/src")
mod = root / "AndroidMod.cpp"
header = root / "SceneRenderer.hpp"
scene = root / "SceneRenderer.cpp"

# Do not consume the replay request on an EGL callback that cannot render.
replace_once(
    mod,
    '    const bool start = gReplayRequested.exchange(false, std::memory_order_acq_rel);\n'
    '    try {\n'
    '        const bool drew = gRenderer.render(display, surface, now, start);\n',
    '    const bool start = gReplayRequested.load(std::memory_order_acquire);\n'
    '    try {\n'
    '        const bool drew = gRenderer.render(display, surface, now, start);\n'
    '        if (start && gRenderer.started()) {\n'
    '            bool expected = true;\n'
    '            gReplayRequested.compare_exchange_strong(expected, false,\n'
    '                std::memory_order_acq_rel, std::memory_order_relaxed);\n'
    '        }\n',
    "retain startup request until valid surface",
)

# Allow the EGL hook to observe that a valid-context startup has occurred.
replace_once(
    header,
    '    bool render(EGLDisplay display, EGLSurface surface, double nowMs,\n'
    '                bool startRequested);\n'
    '    void forgetContext();\n',
    '    bool render(EGLDisplay display, EGLSurface surface, double nowMs,\n'
    '                bool startRequested);\n'
    '    bool started() const { return mStarted; }\n'
    '    void forgetContext();\n',
    "renderer started accessor",
)

# Do not start playback until the correct EGL context/surface has been validated
# and all GL objects have been initialized. Wrong/temporary swap surfaces cannot
# run the animation clock while no animation can be displayed.
replace_once(
    scene,
    'bool SceneRenderer::render(EGLDisplay display, EGLSurface surface,\n'
    '                           double nowMs, bool startRequested) {\n'
    '    if (startRequested) resetPlayback(nowMs);\n'
    '    if (!mStarted || mDone || !mSceneLoaded || surface == EGL_NO_SURFACE ||\n'
    '        eglGetCurrentContext() == EGL_NO_CONTEXT ||\n'
    '        eglGetCurrentDisplay() != display ||\n'
    '        eglGetCurrentSurface(EGL_DRAW) != surface) return false;\n',
    'bool SceneRenderer::render(EGLDisplay display, EGLSurface surface,\n'
    '                           double nowMs, bool startRequested) {\n'
    '    if (!mSceneLoaded || surface == EGL_NO_SURFACE ||\n'
    '        eglGetCurrentContext() == EGL_NO_CONTEXT ||\n'
    '        eglGetCurrentDisplay() != display ||\n'
    '        eglGetCurrentSurface(EGL_DRAW) != surface) return false;\n',
    "validate EGL before starting playback",
)

replace_once(
    scene,
    '    restoreState(preInitState);\n'
    '    if (!glReady) return false;\n\n'
    '    const GlState state = captureState();\n',
    '    restoreState(preInitState);\n'
    '    if (!glReady) return false;\n\n'
    '    if (startRequested) {\n'
    '        resetPlayback(nowMs);\n'
    '        __android_log_print(ANDROID_LOG_INFO, kLogTag,\n'
    '            "Starting Mojang intro on a valid EGL surface (%d x %d)", width, height);\n'
    '    }\n'
    '    if (!mStarted || mDone) return false;\n\n'
    '    const GlState state = captureState();\n',
    "begin animation after validated EGL surface",
)

# The cave was being kept alive at 42% opacity forever. That meant the 98k-triangle
# model was copied, animated, uploaded and drawn on every game frame indefinitely.
# Restore a short fade-out and mark the renderer complete so idle swaps are cheap.
replace_once(
    scene,
    '        float sceneAlpha = 1.0f;\n'
    '        if (frame.phase == animated_mojang::Phase::MenuIdle) {\n'
    '            if (mFinishedAt < 0.0) mFinishedAt = nowMs;\n'
    '            const float fade = animated_mojang::Timeline::unit(\n'
    '                (nowMs - mFinishedAt) / kSceneFadeOutMs);\n'
    '            sceneAlpha = 1.0f - 0.58f * fade; // retain a 42% cave backdrop under the menu UI\n'
    '        }\n'
    '        drawScene(static_cast<float>(width), static_cast<float>(height), elapsed,\n'
    '                  frame, mCameraFrame, sceneAlpha);\n'
    '        drew = true;\n',
    '        float sceneAlpha = 1.0f;\n'
    '        if (frame.phase == animated_mojang::Phase::MenuIdle) {\n'
    '            if (mFinishedAt < 0.0) mFinishedAt = nowMs;\n'
    '            sceneAlpha = 1.0f - animated_mojang::Timeline::unit(\n'
    '                (nowMs - mFinishedAt) / kSceneFadeOutMs);\n'
    '        }\n'
    '        if (sceneAlpha <= 0.001f) {\n'
    '            mDone = true;\n'
    '            mBaseTriangles.clear();\n'
    '            mDrawTriangles.clear();\n'
    '            __android_log_print(ANDROID_LOG_INFO, kLogTag,\n'
    '                "Mojang intro and cave sequence finished; idle renderer disabled");\n'
    '            restoreState(state);\n'
    '            return false;\n'
    '        }\n'
    '        drawScene(static_cast<float>(width), static_cast<float>(height), elapsed,\n'
    '                  frame, mCameraFrame, sceneAlpha);\n'
    '        drew = true;\n',
    "fade and stop cave renderer",
)

print("Patched valid-surface startup gating and finite cave-render lifetime")
