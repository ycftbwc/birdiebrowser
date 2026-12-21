# Architectural & Engineering Decisions

This document records BirdieBrowser's pinned versions, `Performance > Security > Privacy`
tradeoff evaluations, toolchain/PGO design, excluded features, and CI fallback ladder.

## 1. Pinned Upstream Base: Firefox `162.0.1`

- **Base tag**: `FIREFOX_162_0_1_RELEASE` (`ce6adfe35a9021167733ceda961c17a59df8928b`)
- **Tarball**: `https://archive.mozilla.org/pub/firefox/releases/162.0.1/source/firefox-162.0.1.source.tar.xz`
  (SHA-256: `7fd0dd43adb05edd1bb2b323d5779739fda959b65031ce55d5ddb388a108c76f`)
- **Why `162.0.1` over `162.0.2`**:
  - LibreWolf's latest release as of 2026-12-21 is `162.0.1-1` (`codeberg.org/librewolf/source`),
    so LibreWolf's patches apply cleanly to `162.0.1` without rebasing.
  - Firefox `162.0.2` (latest stable) immediately serves as a live test case for the scheduled
    `upstream-check.yml` workflow.
- **Why Rapid Release `162.0.1` over `153.9.0esr` (Mullvad Browser)**:
  - `162.0.1` is 9 major releases ahead of `153.9.0esr` in SpiderMonkey, WebRender, CSS/DOM, and
    HTTP/3 performance. Under `Performance > Security > Privacy`, shipping an older ESR engine
    would give up substantial JS/rendering speed.
  - Most Mullvad-specific commits are Tor/RFP/letterboxing/NoScript/Mullvad-extension patches
    that are explicitly excluded. All zero-cost Mullvad hardening and debloating patches are
    small (9–71 lines) and cleanly ported to `162.0.1`.

## 2. Priority Rule Audit (`Performance > Security > Privacy`)

| Feature / Flag | Evidence of Measurable Performance / Memory Cost | BirdieBrowser Decision |
|---|---|---|
| **C++ STL hardening (`--enable-stl-hardening`)** | Mozilla Bug 1994767 measured **2.19%–2.4% Speedometer3 regressions** on Linux (`-D_GLIBCXX_ASSERTIONS=1` / libc++ extensive hardening). | **Disabled** (`--disable-stl-hardening`). |
| **Stack hardening (`--enable-hardening`)** | Adds `-fstack-protector-strong` and `-fstack-clash-protection` stack-guard/probing code in function prologues/epilogues. | **Disabled** (`--disable-hardening`). Zero-runtime-cost ELF mitigations (`-Wl,-z,relro,-z,now,-z,noexecstack`) and `-fstrict-flex-arrays=1` are kept. |
| **Auto var init (`-ftrivial-auto-var-init=pattern\|zero`, `-fwrapv`)** | Mozilla Bug 1546873 / 1514965 measured **~2% Speedometer** and **1%–10% tp6** page-load regressions. | **Disabled** (omitted from `CFLAGS`/`CXXFLAGS`). |
| **Control Flow Integrity (`-fsanitize=cfi`)** | Chromium CFI benchmarks show ~2.8% median (up to 12% layout) overhead and code-size bloat. | **Disabled** (not enabled). |
| **RLBox WASM SFI sandboxing (`--with-wasm-sandboxed-libraries`)** | USENIX Security '20 (Narayan et al., `sec20-narayan.pdf`) measured ~1.6 MB/sandbox plus SFI bounds-check/trampoline overhead across `graphite`, `ogg`, `hunspell`, `expat`, `woff2`, `soundtouch`. | **Disabled** (`--without-wasm-sandboxed-libraries`). |
| **ResistFingerprinting (`privacy.resistFingerprinting`)** | Caps `requestAnimationFrame` / timers, breaks high-refresh displays, restricts canvas/WebGL paths, and harms benchmark throughput. | **Disabled** (`false`). |
| **Letterboxing (`privacy.resistFingerprinting.letterboxing`)** | Explicitly rejected by user preference; breaks viewport utilization. | **Disabled** (`false`). |
| **SpiderMonkey JIT / WASM / WebGL / WebRender** | Disabling JIT causes multi-x JS slowdowns; disabling GPU WebRender harms MotionMark and scrolling. | **All enabled at full speed** (no JIT-restriction patch or pref). |
| **Global `-ffp-contract=fast`** | Mercury enables it, but global FMA contraction can violate IEEE-754 JS/WebGL floating-point semantics. | **Omitted**; keep strict `-O3 -march=x86-64-v2` (optional `v3`). |
| **Fission Site Isolation** | USENIX Security '19 (`sec19-reis.pdf`) noted RAM cost for cross-site iframes, but Fission is mandatory/hardwired in Firefox 162 desktop builds. | **Keep upstream default** (zero delta vs stock Firefox 162). |
| **RELRO, BIND_NOW, NX, PIE, ASLR, seccomp-bpf sandbox** | Load-time or kernel-enforced; effectively zero steady-state runtime overhead. | **Enabled**. |
| **WebRTC (`--disable-webrtc` + `media.peerconnection.enabled=false`)** | User explicitly disables WebRTC; removing it reduces binary size and attack surface with zero perf cost. | **Disabled at compile-time and runtime** (pending CI compile verification; if Firefox 162 headers cannot compile cleanly with `--disable-webrtc`, fall back to runtime disable and record compiler log here). |
| **NoScript & Mullvad Browser Extension** | User explicitly rejected NoScript and Mullvad extension. | **Excluded**. |
| **uBlock Origin (`1.78.0`)** | User wants ad/tracker blocking; uBO generally speeds up real-world browsing (benchmarks run clean/consistent or with default profile). | **Bundled offline** via `distribution/extensions/uBlock0@raymondhill.net.xpi` with PBM enabled. |

## 3. Official Mozilla Taskcluster Toolchains & Upstream PGO

Instead of running `./mach bootstrap` or mixing Ubuntu's LLVM with Rust's bundled LLVM, CI downloads
Mozilla's exact pinned Taskcluster release artifacts for Firefox `162.0.1`
(`gecko.v2.mozilla-release.shippable.revision.ce6adfe35a9021167733ceda961c17a59df8928b.firefox.linux64-opt`,
taskId `W_9o9gP8R86RQtiHGq9ZEA`):

- Matching `clang` + `lld` + `rustc` LLVM versions for cross-language ThinLTO (`--enable-lto=cross,thin`).
- Official `profdata.tar.xz` (`eZaG4D_ES8C6928QF5FohA`, 18.4 MiB) containing `merged.profdata` and `en-US.log`,
  giving full upstream PGO (`--enable-profile-use=cross`) without running a second multi-hour instrumented build.
- Official `sysroot-x86_64-linux-gnu.tar.zst` for broad Linux distro glibc portability.
- Pinned IDs live in `config/toolchains.json`; `scripts/fetch_toolchains.py` also supports dynamic lookup via
  Taskcluster index when updating to future Firefox versions.

> **Important**: `MOZ_AUTOMATION` is intentionally NOT set. In Firefox 162's `build/moz.configure/lto-pgo.configure`,
> setting `MOZ_AUTOMATION` with PGO promotes implicit LTO to **full LTO (`-flto`)**, which OOMs 16 GB runners.
> We always pass `--enable-lto=cross,thin` explicitly.

## 4. Branding & Permissions Choices

- **Branding**: Reuse `browser/branding/unofficial` with text-only string patching to `BirdieBrowser`
  (`configure.sh`, `brand.ftl`, `brand.dtd`, `brand.properties`) so zero AI-generated artwork is added.
- **Permissions (`browser/app/permissions`)**: Strip Mozilla `uitour`, `remote-troubleshooting`, and
  `about:welcome` `autoplay-media` entries (Mullvad `BB 41457`). Keep `https://addons.mozilla.org` `install`
  permission so installing extensions from AMO remains frictionless (LibreWolf usability).
- **System extensions (`browser/extensions/moz.build`)**: Strip `formautofill`, `ipp-activator`, and
  `search-detection`. Keep `webcompat`, `pictureinpicture`, and `newtab` to avoid breaking sites or
  Firefox settings/home internals (while disabling newtab content/wallpapers via prefs & policies).
- **JXL (`image.jxl.enabled`)**: Verified `value: true` by default in Firefox `162.0.1` `StaticPrefList.yaml`,
  so no extra patch is needed (only `--enable-jxl` in `mozconfig.base`).

## 5. Free GitHub-Hosted Runner Build Architecture & Fallback Ladder

Free GitHub-hosted `ubuntu-24.04` runners provide 4 vCPU, 16 GB RAM, ~14 GB free default disk (expandable
via cleanup to ~40–50 GB), 6-hour max job duration, 10 GB Actions cache limit, and 2 GB max single release asset.

- **Resumable pipeline**: `prep` -> `compile_01` -> `compile_02` -> `compile_03` -> isolated `link` -> `release`.
- **State transfer**: `scripts/ci_state.py` compresses `source + objdir` with `zstd -3`, splits into `1800M`
  chunks, and stores them on a temporary draft GitHub Release (`ci-state-<run_id>`), preserving state on
  `link` failure so fixes can resume via `resume_state_tag`.
- **Isolated ThinLTO link**: `scripts/ci_compile.sh` compiles all prerequisites of `toolkit/library/build/target`
  (all C/C++/Rust object files and `libgkrust.a`) in time-boxed 4.5-hour slices, leaving the memory-heavy
  `libxul.so` ThinLTO link + packaging + headless smoke test for the dedicated `link` job (with 16 GB swap).

Fallback ladder (drop ONLY after a documented failed CI run):
- **Rung 0 (default)**: `--enable-lto=cross,thin`, upstream PGO, `MOZ_THINLTO_JOBS=4`, `MOZ_THINLTO_IMPORT_LIMIT=50`.
- **Rung 1**: `--enable-lto=cross,thin`, upstream PGO, `MOZ_THINLTO_JOBS=1`, `MOZ_THINLTO_IMPORT_LIMIT=10`, 20 GB swap.
- **Rung 2**: `--enable-lto=thin` (C++ ThinLTO only, no Rust cross-LTO), upstream PGO, `MOZ_THINLTO_JOBS=2`, `MOZ_THINLTO_IMPORT_LIMIT=20`.
- **Rung 3**: No LTO, upstream PGO (`--enable-profile-use=cross`).

## 6. CI Verification Log

_No CI runs executed yet (Phase 2 in progress; workflows staged in `ci-pending/`)._
