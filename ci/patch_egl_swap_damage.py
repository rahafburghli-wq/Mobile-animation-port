#!/usr/bin/env python3
"""Hook both Android EGL presentation APIs for the Mojang renderer."""

from pathlib import Path

path = Path("android-port/src/AndroidMod.cpp")
source = path.read_text(encoding="utf-8")


def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor in {path}, found {count}")
    source = source.replace(old, new, 1)


replace_once(
    "#include <mutex>\n\n#include <EGL/egl.h>\n",
    "#include <algorithm>\n#include <cstdint>\n#include <mutex>\n#include <vector>\n\n#include <EGL/egl.h>\n",
    "EGL hook includes",
)

replace_once(
    "using EglSwapBuffers = EGLBoolean (*)(EGLDisplay, EGLSurface);\n"
    "std::atomic_bool gEnabled{false};\n"
    "std::atomic_bool gReplayRequested{false};\n"
    "std::atomic_bool gInSwap{false};\n"
    "EglSwapBuffers gOriginalSwapBuffers = nullptr;\n"
    "pl::memory::FuncPtr gOriginalSwapBuffersRaw = nullptr;\n"
    "SceneRenderer gRenderer;\n"
    "std::unique_ptr<pl::memory::HookHandle> gSwapHook;\n"
    "std::mutex gHookMutex;\n",
    "using EglSwapBuffers = EGLBoolean (*)(EGLDisplay, EGLSurface);\n"
    "using EglSwapBuffersWithDamage = EGLBoolean (*)(EGLDisplay, EGLSurface, EGLint*, EGLint);\n"
    "std::atomic_bool gEnabled{false};\n"
    "std::atomic_bool gReplayRequested{false};\n"
    "std::atomic_bool gInSwap{false};\n"
    "std::atomic_uint64_t gPresentedFrames{0};\n"
    "EglSwapBuffers gOriginalSwapBuffers = nullptr;\n"
    "EglSwapBuffersWithDamage gOriginalSwapBuffersWithDamage = nullptr;\n"
    "pl::memory::FuncPtr gOriginalSwapBuffersRaw = nullptr;\n"
    "pl::memory::FuncPtr gOriginalSwapBuffersWithDamageRaw = nullptr;\n"
    "SceneRenderer gRenderer;\n"
    "std::vector<std::unique_ptr<pl::memory::HookHandle>> gSwapHooks;\n"
    "std::vector<void*> gHookTargets;\n"
    "std::mutex gHookMutex;\n",
    "EGL hook state",
)

start = source.index("EGLBoolean hookedEglSwapBuffers(")
end = source.index("\nbool loadImage(", start)

new_hooks = r'''bool renderForPresentedFrame(EGLDisplay display, EGLSurface surface) {
    const auto frameNumber = gPresentedFrames.fetch_add(1, std::memory_order_relaxed) + 1;
    if (frameNumber <= 3) {
        __android_log_print(ANDROID_LOG_INFO, "AnimatedMojangMobile",
                            "EGL presentation hook reached (frame=%llu, surface=%p)",
                            static_cast<unsigned long long>(frameNumber), surface);
    }
    static const auto epoch = std::chrono::steady_clock::now();
    const auto now = std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now() - epoch).count();
    if (!gScreenState.shouldRender(now)) {
        if (frameNumber <= 3) {
            __android_log_print(ANDROID_LOG_INFO, "AnimatedMojangMobile",
                                "Renderer gated by launcher screen state (elapsed_ms=%.1f)", now);
        }
        return false;
    }
    const bool start = gReplayRequested.exchange(false, std::memory_order_acq_rel);
    try {
        const bool drew = gRenderer.render(display, surface, now, start);
        if (frameNumber <= 3 || (frameNumber % 600 == 0)) {
            __android_log_print(ANDROID_LOG_INFO, "AnimatedMojangMobile",
                                "Renderer frame=%llu drew=%d start=%d elapsed_ms=%.1f",
                                static_cast<unsigned long long>(frameNumber), drew ? 1 : 0,
                                start ? 1 : 0, now);
        }
        return drew;
    } catch (...) {
        __android_log_print(ANDROID_LOG_ERROR, "AnimatedMojangMobile",
                            "Unhandled exception in the Android scene renderer");
        gEnabled.store(false, std::memory_order_release);
        return false;
    }
}

EGLBoolean hookedEglSwapBuffers(EGLDisplay display, EGLSurface surface) {
    EglSwapBuffers original = gOriginalSwapBuffers;
    if (original == nullptr) original = reinterpret_cast<EglSwapBuffers>(gOriginalSwapBuffersRaw);
    if (original == nullptr) return EGL_FALSE;
    if (gEnabled.load(std::memory_order_relaxed) &&
        !gInSwap.exchange(true, std::memory_order_acq_rel)) {
        struct SwapGuard {
            ~SwapGuard() { gInSwap.store(false, std::memory_order_release); }
        } guard;
        (void)renderForPresentedFrame(display, surface);
        return original(display, surface);
    }
    return original(display, surface);
}

EGLBoolean hookedEglSwapBuffersWithDamageKHR(EGLDisplay display, EGLSurface surface,
                                               EGLint* rects, EGLint rectCount) {
    EglSwapBuffersWithDamage original = gOriginalSwapBuffersWithDamage;
    if (original == nullptr) {
        original = reinterpret_cast<EglSwapBuffersWithDamage>(gOriginalSwapBuffersWithDamageRaw);
    }
    if (original == nullptr) return EGL_FALSE;
    if (gEnabled.load(std::memory_order_relaxed) &&
        !gInSwap.exchange(true, std::memory_order_acq_rel)) {
        struct SwapGuard {
            ~SwapGuard() { gInSwap.store(false, std::memory_order_release); }
        } guard;
        const bool drew = renderForPresentedFrame(display, surface);
        if (drew) {
            EGLint width = 0, height = 0;
            if (eglQuerySurface(display, surface, EGL_WIDTH, &width) == EGL_TRUE &&
                eglQuerySurface(display, surface, EGL_HEIGHT, &height) == EGL_TRUE &&
                width > 0 && height > 0) {
                EGLint fullDamage[4] = {0, 0, width, height};
                return original(display, surface, fullDamage, 1);
            }
        }
        return original(display, surface, rects, rectCount);
    }
    return original(display, surface, rects, rectCount);
}

bool installSwapHook(pl::log::Logger& logger) {
    std::lock_guard lock(gHookMutex);
    if (!gSwapHooks.empty()) {
        bool allInstalled = true;
        for (const auto& hook : gSwapHooks) allInstalled = allInstalled && hook && hook->installed();
        if (allInstalled) return true;
    }
    if (gEglHandle == nullptr) gEglHandle = dlopen("libEGL.so", RTLD_NOW | RTLD_LOCAL);
    if (gEglHandle == nullptr) {
        logger.error("Could not open libEGL.so; Android animation presentation hooks were not installed");
        return false;
    }

    void* standardTarget = dlsym(gEglHandle, "eglSwapBuffers");
    if (standardTarget == nullptr) standardTarget = dlsym(RTLD_DEFAULT, "eglSwapBuffers");
    void* damageTarget = dlsym(gEglHandle, "eglSwapBuffersWithDamageKHR");
    if (damageTarget == nullptr) damageTarget = dlsym(RTLD_DEFAULT, "eglSwapBuffersWithDamageKHR");
    if (damageTarget == nullptr) damageTarget = dlsym(gEglHandle, "eglSwapBuffersWithDamageEXT");
    if (damageTarget == nullptr) damageTarget = dlsym(RTLD_DEFAULT, "eglSwapBuffersWithDamageEXT");
    if (damageTarget == nullptr) {
        damageTarget = reinterpret_cast<void*>(eglGetProcAddress("eglSwapBuffersWithDamageKHR"));
    }
    if (damageTarget == nullptr) {
        damageTarget = reinterpret_cast<void*>(eglGetProcAddress("eglSwapBuffersWithDamageEXT"));
    }

    bool installedAny = false;
    if (damageTarget != nullptr) {
        auto hook = std::make_unique<pl::memory::HookHandle>(
            damageTarget,
            reinterpret_cast<pl::memory::FuncPtr>(&hookedEglSwapBuffersWithDamageKHR),
            &gOriginalSwapBuffersWithDamageRaw,
            pl::memory::HookPriority::Lowest);
        if (hook->installed()) {
            gOriginalSwapBuffersWithDamage =
                reinterpret_cast<EglSwapBuffersWithDamage>(gOriginalSwapBuffersWithDamageRaw);
            gHookTargets.push_back(damageTarget);
            gSwapHooks.push_back(std::move(hook));
            installedAny = true;
            logger.info("Installed EGL swap-with-damage presentation hook");
        } else {
            logger.warn("Preloader could not hook eglSwapBuffersWithDamageKHR; trying other EGL presentation entry points");
        }
    } else {
        logger.warn("eglSwapBuffersWithDamageKHR was not exported by libEGL.so");
    }

    if (standardTarget != nullptr &&
        std::find(gHookTargets.begin(), gHookTargets.end(), standardTarget) == gHookTargets.end()) {
        auto hook = std::make_unique<pl::memory::HookHandle>(
            standardTarget,
            reinterpret_cast<pl::memory::FuncPtr>(&hookedEglSwapBuffers),
            &gOriginalSwapBuffersRaw,
            pl::memory::HookPriority::Lowest);
        if (hook->installed()) {
            gOriginalSwapBuffers = reinterpret_cast<EglSwapBuffers>(gOriginalSwapBuffersRaw);
            gHookTargets.push_back(standardTarget);
            gSwapHooks.push_back(std::move(hook));
            installedAny = true;
            logger.info("Installed standard eglSwapBuffers presentation hook");
        } else {
            logger.warn("Preloader could not hook eglSwapBuffers");
        }
    }

    if (!installedAny) {
        logger.error("Could not hook eglSwapBuffers or eglSwapBuffersWithDamageKHR; Android animation port remains disabled");
        return false;
    }
    __android_log_print(ANDROID_LOG_INFO, "AnimatedMojangMobile",
                        "Installed %zu EGL presentation hook(s)", gSwapHooks.size());
    return true;
}

void removeSwapHook() {
    std::lock_guard lock(gHookMutex);
    gEnabled.store(false, std::memory_order_release);
    for (auto& hook : gSwapHooks) {
        if (hook) hook->reset();
    }
    gSwapHooks.clear();
    gHookTargets.clear();
    gOriginalSwapBuffers = nullptr;
    gOriginalSwapBuffersWithDamage = nullptr;
    gOriginalSwapBuffersRaw = nullptr;
    gOriginalSwapBuffersWithDamageRaw = nullptr;
}
'''
source = source[:start] + new_hooks + source[end:]

replace_once(
    "        if (!installSwapHook(mSelf.getLogger())) {\n",
    "        // Reassert auto-start after registering the inner module, which may have a stale saved OFF value.\n"
    "        gEnabled.store(true, std::memory_order_release);\n"
    "        gReplayRequested.store(true, std::memory_order_release);\n"
    "        __android_log_print(ANDROID_LOG_INFO, \"AnimatedMojangMobile\", \"Starting automatic Mojang intro playback\");\n"
    "        if (!installSwapHook(mSelf.getLogger())) {\n",
    "automatic startup playback",
)
replace_once(
    "        gEnabled.store(enabled, std::memory_order_release);\n"
    "        if (enabled) gReplayRequested.store(true, std::memory_order_release);\n",
    "        gEnabled.store(enabled, std::memory_order_release);\n"
    "        __android_log_print(ANDROID_LOG_INFO, \"AnimatedMojangMobile\", \"Inner animation module toggled: %s\", enabled ? \"ON\" : \"OFF\");\n"
    "        if (enabled) gReplayRequested.store(true, std::memory_order_release);\n",
    "module-toggle diagnostics",
)

path.write_text(source, encoding="utf-8")
print("Patched both EGL presentation paths and added runtime diagnostics")
