# BirdieBrowser

BirdieBrowser is a **performance-first**, maintainable **patch-based soft fork** of Mozilla Firefox
for Linux `x86_64` (baseline `x86-64-v2`, optional `x86-64-v3`).

It does **not** vendor a copy of the Firefox source tree. Instead, it stores small, single-purpose,
attributed patches, `mozconfig` templates, preferences, enterprise policies, and CI/maintenance scripts
applied cleanly on top of upstream Firefox stable source tarballs.

## Priorities

`Performance > Security > Privacy`

Every hardening or privacy feature with a measurable runtime cost (e.g., CFI, STL hardening,
`--enable-hardening`, `-ftrivial-auto-var-init`, RLBox WASM sandboxing, `resistFingerprinting`,
letterboxing) is disabled or omitted. Zero-runtime-cost hardening, debloating, and safe defaults
are kept. See [DECISIONS.md](DECISIONS.md) for the full audit and citations.

## What Is Included

- **Base**: Mozilla Firefox `162.0.1` (`FIREFOX_162_0_1_RELEASE`)
- **Performance (Mercury-style + upstream PGO/ThinLTO)**:
  - Official Mozilla Taskcluster Clang/LLD/Rust toolchains + upstream `profdata.tar.xz` PGO
  - Cross-language ThinLTO (`--enable-lto=cross,thin`) with raised import limit (`50`)
  - `-O3 -march=x86-64-v2` (optional `x86-64-v3`), `--enable-rust-simd`, `-Wl,-O3`
  - `--without-wasm-sandboxed-libraries`, `--disable-hardening`, `--disable-stl-hardening`
  - Fast WebRender/HTTP3/connection/cache defaults in `config/birdie.cfg`
- **Debloating (Mullvad Browser + LibreWolf)**:
  - Compile-time telemetry/data reporting removal, `pingsender` removed, OpenAI/ML backend trimmed
  - RemoteSettings allowlist blocker, Normandy & Nimbus Experiments disabled, IP Protection removed
  - Language packs auto-install removed, wallpapers disabled, unnecessary system extensions stripped
  - Urlbar interventions, `about:firefoxview`, and Mozilla UITour/remote-troubleshooting permissions removed
  - `--disable-webrtc` (+ runtime `media.peerconnection.enabled = false`), no NoScript, no Mullvad extension
- **Zero-Cost Hardening (Mullvad Browser + LibreWolf + arkenfox)**:
  - Content access restrictions, blocked `chrome://*/locale/` probing, NTLM/Negotiate auth disabled
  - External app probing prevented, empty Linux network ID, Alt-Svc cleared on shutdown
  - Extension `setUninstallURL` blocked, clean clipboard copy (no source URL)
  - Zero-cost prefs: HTTPS-Only, Global Privacy Control, ETP Strict, TLS 1.2+, CRLite, IDN punycode
- **Minimalist UI & Usability (LibreWolf)**:
  - Compact density, bare navbar (Back, Forward, Reload, URL bar, Downloads), `about:blank` homepage
  - No bookmarks toolbar, no sidebar revamp, no tab hover preview, no onboarding/AI/Pocket nags
  - AutoConfig with user override support (`~/.config/birdiebrowser/birdie.overrides.cfg`)
  - Offline bundled **uBlock Origin `1.78.0`** (enabled in Private Browsing Mode)

## Repository Layout

```text
FIREFOX_VERSION          Pinned upstream Firefox version (162.0.1)
FIREFOX_REVISION         Exact upstream git commit SHA
REVISION                 BirdieBrowser packaging revision
UBLOCK_VERSION           Bundled uBlock Origin version (1.78.0)
config/
  toolchains.json        Pinned Mozilla Taskcluster toolchain/PGO IDs + uBO/geckodriver SHA-256
  mozconfig.base         Shared build flags
  mozconfig.x86-64-v2    Baseline ISA flags (x86-64-v2)
  mozconfig.x86-64-v3    Optional ISA flags (x86-64-v3)
  birdie.cfg             AutoConfig default preferences (documented)
  defaults/pref/         AutoConfig loader
  distribution/          Enterprise policies.json (verified vs Firefox 162.0.1 schema)
package/                 Wrapper script and .desktop file
patches/
  series                 Ordered list of patches
  manifest.json          Feature, description, upstream origin, version/commit, and license per patch
  01-debloat/
  02-performance/
  03-hardening/
  04-usability-and-ui/
  05-extensions/
scripts/                 Fetch, patch, validate, mozconfig, state transfer, compile, package, benchmark, update
.github/workflows/       GitHub Actions CI (staged in ci-pending/ until Phase 3)
```

## How to Add or Update a Patch

1. Place a small, single-purpose unified diff (`-p1`) under the matching `patches/<layer>/` directory.
2. Add its relative path to `patches/series` in dependency order.
3. Add a matching entry (with `description`, `origin`, `version`, `license`) to `patches/manifest.json`.
4. Run `python3 scripts/validate_patches.py` to check parity and metadata.
5. Push to trigger `.github/workflows/validate.yml`, which fetches upstream Firefox `162.0.1`,
   applies `patches/series`, and runs `./mach configure` for both `x86-64-v2` and `x86-64-v3`.

## How to Update to a New Firefox Stable Release

1. Weekly `.github/workflows/upstream-check.yml` checks `product-details.mozilla.org` for new stable
   releases, tests `patches/series`, and opens an issue listing any failing patches.
2. Update version pins and Taskcluster toolchain IDs with:
   ```bash
   python3 scripts/update_upstream.py --bump <new_version>
   ```
3. Fix any reported patch failures, bump/reset `REVISION` to `1`, verify `validate.yml` passes,
   and run `build.yml`.

## How to Cut a Release

1. Ensure `validate.yml` is green on `main`.
2. In GitHub Actions, run **Build BirdieBrowser** (`build.yml`) with:
   - `isa`: `x86-64-v2` (baseline) or `x86-64-v3` (optional)
   - `fallback_rung`: `0` (only lower if a higher rung fails CI; see `DECISIONS.md`)
   - `publish_release`: `true`
3. Wait for `prep -> compile_01..03 -> link -> release` to complete. The release workflow publishes
   `birdiebrowser-<FIREFOX_VERSION>-r<REVISION>-linux-<ISA>.tar.xz` and its `.sha256` checksum.
4. Run **Headless Benchmarks** (`benchmark.yml`) with the new release tag to record medians against
   upstream official Firefox.
