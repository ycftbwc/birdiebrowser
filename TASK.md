# Introduction to Task

Create a maintainable soft fork of Mozilla Firefox for Linux, tuned for the best
possible performance. "Soft fork" means a patch-based project: patches, config
files and scripts applied on top of upstream Firefox stable release tags. It
does NOT mean a full copy of the Firefox source tree. The goal is a system that
brings most features of other browsers into Firefox without writing much new
code, by reusing, adapting and attributing existing patches wherever possible.

Do the whole task in one autonomous run, with no milestones and no approvals.
Make decisions yourself, record them, and keep going. Stop and ask me only for
the hard blockers listed under "When blocked".

Avoid running CI until the end. Write, review and commit everything first. CI
only starts in Phase 3 below.

## Priorities

Performance > Security > Privacy.

Performance always wins a conflict, with no exceptions and no "acceptable" loss,
even 1-2%. Any hardening or privacy feature with a measurable performance cost
must be disabled or opt-in. Research which features carry a cost (for example
CFI) and list them in DECISIONS.md. Security and privacy work that costs no
performance (patches, safe defaults, sandbox settings) is still wanted.

## Features to bring in

- Mullvad Browser hardening and debloating
- Usability from Librewolf
- Performance and optimizations from Mercury
- arkenfox userjs hardening

## Stuff I prefer

When I used Mullvad I disabled WebRTC and deleted the extension. I dont want
NoScript too. I also dont like letterboxing.

I want a very minimalist UI.

Also strip down and debloat Firefox as much as you can. In every layer.

## Output

- Target: Linux x86_64, baseline x86-64-v2.
- Release artifact: a tarball published as a GitHub Release asset.
- Optional x86-64-v3 tarball: add the build configuration and a workflow switch,
  but only publish it if benchmarks show a clear win.

## Maintainability requirements

- Patches are organized by feature, each with a short description and its origin
  (project, commit/version, license).
- Scripts handle: fetching the upstream source, applying the patch series, and
  updating to a new upstream stable release.
- A scheduled workflow detects new Firefox stable releases and tries to apply
  the patches. If they fail, it opens an issue listing which patches need
  fixing.
- Write a README explaining the architecture, how to add or update a patch, and
  how to cut a release.

# The coding environment

- Work in the directory TASK.md is in. Project name = that directory's name.
- Create a new public GitHub repository for the project
- For more context, read /home/user/agentcontext/AGENTS.md.
- Use the Keenable search skill for deep research. Look at how the projects
  above actually implement their features before deciding anything. Verify all
  Firefox args, flags and patches against the exact Firefox version we target.
  Do not rely on memory for them.

## Hard rules

- NEVER compile, build or run anything heavy on my local machine.
- Do NOT download the Firefox source locally.
- Do NOT install packages (pacman or anything else).
- Locally you may only edit files, use git.
- All validation, building and benchmarking happens on GitHub Actions, using
  only free GitHub-hosted runners. No paid runners, no billing, no external
  servers, no other CI. The design must not depend on paying for anything.
- Do not trigger any workflow before Phase 3. Keep workflow files in a
  `ci-pending/` folder, and only move them to `.github/workflows/` at the start
  of Phase 3. Pushing code without workflows is fine.

## Phase 1: Research and version pinning

- Find the Firefox stable version that the other projects currently support, and
  pin our base to a version where most of their patches already match exactly.
  Document the choice.
- Read the real source files through the web (firefox source, the other
  projects' repositories) so every patch you write has exact, current context.
  Never write a patch from memory.

## Phase 2: Write everything without CI

Write in this order, committing often:

1. Repo scaffold, patch system, update scripts, README, DECISIONS.md,
   PROGRESS.md.
2. Build configuration: args for official build, ThinLTO, upstream PGO,
   x86-64-v2, no symbols, shipped targets only, pinned clang and lld.
3. Debloating layer.
4. Performance optimizations (Mercury-style flags and tuning).
5. Hardening that passes the performance rule.
6. Other features.
7. uBlock Origin bundling.
8. Workflows (in `ci-pending/`): validation, staged full build, benchmark,
   release, scheduled upstream check.

Rules for writing blind:

- Prefer unmodified patches from the other projects over writing new ones.
- Keep each patch small, single-purpose and tied to one feature, so a failure is
  easy to find and fix.
- Review every patch against the pinned version's source, line by line,
  including context lines and file paths.
- Order patches so one failing feature never blocks the others.
- Mark every patch and workflow as unverified in PROGRESS.md until CI proves it.

Build design (free runners: 4 vCPU, 16 GB RAM, small disk, 6-hour job limit, 10
GB cache limit; verify the current limits in the GitHub docs):

- A chain of resumable jobs, each under about 5.5 hours.
- Intermediate state passed between jobs via artifacts or release assets (check
  size limits), because the cache is too small.
- Free disk space at the start of every job, and add swap if the link needs it.
- The final ThinLTO link isolated in its own job, tuned for 16 GB of RAM.
- A cheap validation job (patch-apply and GN config only), separate from the
  full build.
- Manual trigger for full builds, a hard timeout on every job, and a build time
  and size summary on every run.

If Firefox compilation is easier than I thought we can use a simpler CI routine.

## Phase 3: CI, at the very end

1. Move the workflows to `.github/workflows/`.
2. Run the cheap validation job first. Fix every patch failure and workflow
   error until it passes. Do this loop fast and repeat as often as needed,
   because it only takes minutes.
3. Only when validation is fully green, start the full chained build. Each full
   build can take many hours, so do not use full builds to find patch errors.
4. Fix build failures, then produce the tarball and a release.
5. Run the benchmarks against a reference build (upstream Firefox): Speedometer,
   JetStream, MotionMark or equivalents that work headless. Run each several
   times and store median results in the repo. Revert or make opt-in anything
   that measurably hurts them. If a benchmark cannot run on CI, say so in the
   final report.

Fallback ladder, only if the full configuration provably fails after real
attempts (record each failure and its logs in DECISIONS.md):

1. Lower ThinLTO parallelism and use swap.
2. Apply ThinLTO to fewer targets.
3. PGO without LTO. Always try the highest rung first, and never drop down
   without a failed CI run to show why.

## Progress and resuming

Keep PROGRESS.md updated after every significant step. It lists what is done,
what is in progress, what is verified by a passing CI run, what is unverified,
and what comes next. If your session is interrupted, you must be able to resume
from this file alone.

## When blocked

Stop and ask me only for: GitHub authentication that git cannot handle, or a
package you truly need installed locally. For everything else (technical
choices, failed patches, unsupported features), pick the best option, record it
in DECISIONS.md, and continue. If a feature cannot be done, skip it, explain
why, and move on. If you run low on time, finish the earlier items fully instead
of starting everything half-way.

## Final report

Give me a short report: what works and was verified by CI, what is untested,
what was skipped and why, which fallback rung we reached and its estimated
performance cost, benchmark results, build time per full build, and the exact
steps to make a release.
