#!/usr/bin/env python3
"""Patch the mobile renderer's explicit portable-scene dependencies."""

from pathlib import Path

source_path = Path("android-port/src/SceneRenderer.cpp")
source = source_path.read_text(encoding="utf-8")

include_anchor = '#include "SceneRenderer.hpp"\n'
required_includes = (
    '#include "scene/CaveModel.h"\n'
    '#include "scene/CaveOpeningBackdrop.h"\n'
    '#include "scene/CaveOcclusion.h"\n'
)
if not all(line in source for line in required_includes.splitlines()):
    if include_anchor not in source:
        raise SystemExit("SceneRenderer.cpp include anchor missing")
    source = source.replace(include_anchor, include_anchor + required_includes, 1)

namespace_anchor = "} // namespace\n\nbool SceneRenderer::setAssets"
helper = """std::size_t caveBatchEnd(const std::vector<animated_mojang::scene::ProjectedTriangle>& triangles,
                          std::size_t begin) {
    constexpr std::size_t kBatchLimit = 2048;
    if (begin >= triangles.size()) return triangles.size();
    const std::size_t limit = std::min(begin + kBatchLimit, triangles.size());
    std::size_t end = begin + 1;
    // The upper texture bits are animation/sprite flags, not texture bindings.
    while (end < limit &&
           (triangles[end].texture & 0xffffu) == (triangles[begin].texture & 0xffffu)) {
        ++end;
    }
    return end;
}

} // namespace

bool SceneRenderer::setAssets"""
if "std::size_t caveBatchEnd(" not in source:
    if namespace_anchor not in source:
        raise SystemExit("SceneRenderer.cpp helper insertion anchor missing")
    source = source.replace(namespace_anchor, helper, 1)

source_path.write_text(source, encoding="utf-8")
print("Patched portable scene headers and texture batch helper")
