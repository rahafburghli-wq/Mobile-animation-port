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


# Use perspective-correct interpolation on the GPU instead of splitting every
# projected triangle into three quads (18 vertices). This reduces cave upload and
# vertex work by 6x while preserving the original perspective UV mapping.
replace_once(
    header,
    '    struct GlVertex {\n'
    '        float x, y, u, v, r, g, b, a;\n'
    '    };\n',
    '    struct GlVertex {\n'
    '        float x, y, u, v, r, g, b, a, clipW;\n'
    '    };\n',
    "add clip-space W to renderer vertex",
)

replace_once(
    scene,
    '        layout(location = 2) in vec4 aColor;\n'
    '        uniform vec2 uViewport;\n',
    '        layout(location = 2) in vec4 aColor;\n'
    '        layout(location = 3) in float aClipW;\n'
    '        uniform vec2 uViewport;\n',
    "add clip-W vertex attribute",
)

replace_once(
    scene,
    '            gl_Position = vec4(ndc, 0.0, 1.0);\n',
    '            gl_Position = vec4(ndc * aClipW, 0.0, aClipW);\n',
    "enable perspective-correct interpolation",
)

replace_once(
    scene,
    '    glEnableVertexAttribArray(2);\n'
    '    glVertexAttribPointer(2, 4, GL_FLOAT, GL_FALSE, sizeof(GlVertex),\n'
    '                          reinterpret_cast<void*>(offsetof(GlVertex, r)));\n',
    '    glEnableVertexAttribArray(2);\n'
    '    glVertexAttribPointer(2, 4, GL_FLOAT, GL_FALSE, sizeof(GlVertex),\n'
    '                          reinterpret_cast<void*>(offsetof(GlVertex, r)));\n'
    '    glEnableVertexAttribArray(3);\n'
    '    glVertexAttribPointer(3, 1, GL_FLOAT, GL_FALSE, sizeof(GlVertex),\n'
    '                          reinterpret_cast<void*>(offsetof(GlVertex, clipW)));\n',
    "bind clip-W vertex attribute",
)

replace_once(
    scene,
    '        {x, y, u, v, r, g, b, a},\n'
    '        {x + width, y, u + uWidth, v, r, g, b, a},\n'
    '        {x, y + height, u, v + vHeight, r, g, b, a},\n'
    '        {x + width, y + height, u + uWidth, v + vHeight, r, g, b, a},\n',
    '        {x, y, u, v, r, g, b, a, 1.0f},\n'
    '        {x + width, y, u + uWidth, v, r, g, b, a, 1.0f},\n'
    '        {x, y + height, u, v + vHeight, r, g, b, a, 1.0f},\n'
    '        {x + width, y + height, u + uWidth, v + vHeight, r, g, b, a, 1.0f},\n',
    "set clip W for screen-space quads",
)

old_draw_loop = (
    '            const auto positions = triangleQuads(triangle);\n'
    '            const auto uvs = triangleQuadUVs(triangle);\n'
    '            const auto colors = triangleQuadColors(triangle);\n'
    '            constexpr std::array<int, 6> indices{0, 1, 2, 0, 2, 3};\n'
    '            for (std::size_t quad = 0; quad < 3; ++quad) {\n'
    '                for (int index : indices) {\n'
    '                    const auto j = static_cast<std::size_t>(index);\n'
    '                    const auto p = positions[quad][j];\n'
    '                    const auto uv = uvs[quad][j];\n'
    '                    const auto color = colors[quad][j];\n'
    '                    mVertexScratch.push_back({p.x, p.y, uv.x, uv.y,\n'
    '                        color.r, color.g, color.b, triangle.opacity});\n'
    '                }\n'
    '            }\n'
)
new_draw_loop = (
    '            for (std::size_t j = 0; j < 3; ++j) {\n'
    '                const auto p = triangle.points[j];\n'
    '                const auto uv = triangle.uv[j];\n'
    '                const auto color = triangle.colors[j];\n'
    '                const float clipW = 1.0f / std::max(triangle.inverseW[j], 1.0e-6f);\n'
    '                mVertexScratch.push_back({p.x, p.y, uv.x, uv.y,\n'
    '                    color.r, color.g, color.b, triangle.opacity, clipW});\n'
    '            }\n'
)
replace_once(scene, old_draw_loop, new_draw_loop, "draw one perspective-correct triangle")

replace_once(
    scene,
    '        mVertexScratch.reserve(2048 * 18);\n',
    '        mVertexScratch.reserve(2048 * 3);\n',
    "reduce projected vertex scratch allocation",
)


# Once the one-shot sequence has completed, bypass JNI and all GL state queries
# on subsequent swaps. Keep only the lightweight detour so a user can toggle
# the module back on and replay the animation.
replace_once(
    header,
    '    bool started() const { return mStarted; }\n'
    '    void forgetContext();\n',
    '    bool started() const { return mStarted; }\n'
    '    bool finished() const { return mDone; }\n'
    '    void forgetContext();\n',
    "renderer finished accessor",
)

replace_once(
    mod,
    'bool renderForPresentedFrame(EGLDisplay display, EGLSurface surface) {\n'
    '    const auto frameNumber = gPresentedFrames.fetch_add(1, std::memory_order_relaxed) + 1;\n',
    'bool renderForPresentedFrame(EGLDisplay display, EGLSurface surface) {\n'
    '    if (gRenderer.finished() && !gReplayRequested.load(std::memory_order_acquire)) return false;\n'
    '    const auto frameNumber = gPresentedFrames.fetch_add(1, std::memory_order_relaxed) + 1;\n',
    "skip idle EGL frames after one-shot sequence",
)

replace_once(
    scene,
    'bool SceneRenderer::render(EGLDisplay display, EGLSurface surface,\n'
    '                           double nowMs, bool startRequested) {\n'
    '    if (!mSceneLoaded || surface == EGL_NO_SURFACE ||\n',
    'bool SceneRenderer::render(EGLDisplay display, EGLSurface surface,\n'
    '                           double nowMs, bool startRequested) {\n'
    '    if (!startRequested && (!mStarted || mDone)) return false;\n'
    '    if (!mSceneLoaded || surface == EGL_NO_SURFACE ||\n',
    "skip renderer before EGL work when idle",
)

print("Patched valid-surface startup gating and finite cave-render lifetime")
