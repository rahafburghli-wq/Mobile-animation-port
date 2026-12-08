#!/usr/bin/env python3
"""Fix startup visibility so an early HUD state cannot suppress the Mojang intro."""

from pathlib import Path

path = Path("android-port/src/AndroidMod.cpp")
source = path.read_text(encoding="utf-8")

old = """        if (hud) mSeenHud = true;
        // Once the first menu/HUD transition is seen, never draw over gameplay
        // or an in-between loading screen. A bounded startup fallback handles
        // devices whose runtime signature rules are missing or unavailable.
        mCachedVisible = !mSeenMenu && !mSeenHud && nowMs < 20000.0;
        return mCachedVisible;"""

new = """        // Log the first state samples so a device log can distinguish a bad
        // launcher-state signal from a missing EGL presentation hook.
        if (mDebugPolls < 12) {
            __android_log_print(ANDROID_LOG_INFO, "AnimatedMojangMobile",
                "Launcher state sample %u: menu=%d pause=%d hud=%d seenMenu=%d elapsed_ms=%.1f",
                mDebugPolls, showingMenu ? 1 : 0, pauseMenu ? 1 : 0,
                hud ? 1 : 0, mSeenMenu ? 1 : 0, nowMs);
            ++mDebugPolls;
        }

        // Do not let an early HUD signal during Bedrock startup/loading mark
        // gameplay as entered. Some builds report HUD before isShowingMenu()
        // becomes true. That used to permanently hide the entire intro.
        if (hud && mSeenMenu) {
            mSeenHud = true;
            mCachedVisible = false;
            return false;
        }
        if (mSeenHud) {
            mCachedVisible = false;
            return false;
        }

        // Until the first main-menu signal, keep the intro visible even if
        // Preloader briefly classifies the loading screen as HUD. Bound the
        // fallback to 20 seconds if the menu-state hook never becomes ready.
        mCachedVisible = !mSeenMenu && nowMs < 20000.0;
        return mCachedVisible;"""

if new not in source:
    if old not in source:
        raise SystemExit("startup screen-state gate anchor not found")
    source = source.replace(old, new, 1)

member_old = """    bool mSeenHud = false;
    bool mCachedVisible = true;
    double mLastPoll = -1.0;"""
member_new = """    bool mSeenHud = false;
    bool mCachedVisible = true;
    unsigned mDebugPolls = 0;
    double mLastPoll = -1.0;"""
if member_new not in source:
    if member_old not in source:
        raise SystemExit("startup screen-state diagnostics anchor not found")
    source = source.replace(member_old, member_new, 1)

source = source.replace(
    "        mSeenMenu = mSeenHud = false;\n        mLastPoll = -1.0;",
    "        mSeenMenu = mSeenHud = false;\n        mDebugPolls = 0;\n        mLastPoll = -1.0;",
    1,
)

path.write_text(source, encoding="utf-8")
print("Fixed early-HUD startup gate and added first-state diagnostics")
