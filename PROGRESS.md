# BirdieBrowser Build Progress

Updated after every milestone so work can resume from this file alone.

## Status Legend
- `unverified` — written locally, not yet validated by GitHub Actions CI
- `verified` — passed GitHub Actions CI (run ID noted)
- `skipped` — intentionally omitted (reason in `DECISIONS.md`)

## Phase 1: Research & Version Pinning
- [x] Selected Firefox `162.0.1` (`FIREFOX_162_0_1_RELEASE`, `ce6adfe35a9021167733ceda961c17a59df8928b`)
- [x] Audited LibreWolf `162.0.1-1`, Mullvad Browser `153.9.0esr-16.0-1-build2`, Mercury `v.129.0.2`, arkenfox `144.0`, Betterfox `Fastfox.js`, uBlock Origin `1.78.0`
- [x] Verified Taskcluster `162.0.1` shippable toolchains + `profdata.tar.xz` (HTTP 200)
- [x] Audited `Performance > Security > Privacy` tradeoffs and recorded in `DECISIONS.md`

## Phase 2: Write Everything Without CI (`ci-pending/` only)
- [x] Repo scaffold, `LICENSE`, `THIRD_PARTY_LICENSES.md`, `DECISIONS.md`, `PROGRESS.md`, `README.md` (`unverified`)
- [x] Public GitHub repo `https://github.com/ycftbwc/birdiebrowser` created
- [x] Build configuration (`config/toolchains.json`, `config/mozconfig.*`) (`unverified`)
- [x] Maintenance & CI scripts (`scripts/*`) (`unverified`)
- [x] Patch layer `01-debloat` (`unverified` — local zero-fuzz `git apply` OK)
- [x] Patch layer `02-performance` (`unverified` — local zero-fuzz `git apply` OK)
- [x] Patch layer `03-hardening` (`unverified` — local zero-fuzz `git apply` OK)
- [x] Patch layer `04-usability-and-ui` (`unverified` — local zero-fuzz `git apply` OK)
- [x] Patch layer `05-extensions` (`unverified` — local zero-fuzz `git apply` OK)
- [x] Prefs, AutoConfig, policies, launcher (`config/birdie.cfg`, `config/distribution/policies.json`, `package/*`) (`unverified` — schema + source pref checks OK)
- [x] Workflows staged in `ci-pending/` (`validate.yml`, `build.yml`, `benchmark.yml`, `upstream-check.yml`) (`unverified`)

## Phase 3: CI Activation, Build, Release & Benchmarks
- [ ] Move `ci-pending/*.yml` -> `.github/workflows/*.yml`
- [ ] `validate.yml` green (`x86-64-v2` + `x86-64-v3`)
- [ ] `build.yml` `x86-64-v2` Rung 0 green + GitHub Release published
- [ ] `benchmark.yml` (`x86-64-v2` vs official Firefox `162.0.1`, 5 runs each) + medians saved
- [ ] Optional `x86-64-v3` build + benchmark comparison vs `x86-64-v2`
- [ ] Finalize `DECISIONS.md`, `PROGRESS.md`, `README.md`, and `agentcontext`

## Next Step
Move `ci-pending/*.yml` -> `.github/workflows/*.yml`, push, and run `validate.yml`.
