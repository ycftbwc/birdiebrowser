#!/usr/bin/env python3
"""Generate .mozconfig for BirdieBrowser from base + ISA template + fallback rung."""

import argparse
import pathlib
import shutil

def shutil_which(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(f'Missing {name} on PATH')
    return found

ROOT = pathlib.Path(__file__).resolve().parents[1]


def pick_bin(tc: pathlib.Path, cands: list[str], label: str) -> str:
    for rel in cands:
        p = tc / rel
        if p.exists():
            return str(p)
    raise FileNotFoundError(f"Could not find {label} under {tc}; checked {cands}")


def find_exec_under(root: pathlib.Path, names: tuple[str, ...]) -> str | None:
    if not root.exists():
        return None
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name in names and (p.stat().st_mode & 0o111):
            return str(p)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--isa", choices=("x86-64-v2", "x86-64-v3"), required=True)
    ap.add_argument("--rung", type=int, choices=(0, 1, 2, 3), default=0)
    ap.add_argument("--toolchain-dir", required=True)
    ap.add_argument("--objdir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    tc = pathlib.Path(args.toolchain_dir).resolve()
    objdir = pathlib.Path(args.objdir).resolve()
    out = pathlib.Path(args.out).resolve()

    base_txt = (ROOT / "config/mozconfig.base").read_text().strip()
    isa_txt = (ROOT / f"config/mozconfig.{args.isa}").read_text().strip()

    clang = pick_bin(tc, ["clang/bin/clang"], "clang")
    clangxx = pick_bin(tc, ["clang/bin/clang++"], "clang++")
    ar = pick_bin(tc, ["clang/bin/llvm-ar"], "llvm-ar")
    nm = pick_bin(tc, ["clang/bin/llvm-nm"], "llvm-nm")
    ranlib = pick_bin(tc, ["clang/bin/llvm-ranlib"], "llvm-ranlib")
    llvm_profdata = pick_bin(tc, ["clang/bin/llvm-profdata"], "llvm-profdata")
    rustc = pick_bin(tc, ["rustc/bin/rustc"], "rustc")
    cargo = pick_bin(tc, ["rustc/bin/cargo"], "cargo")
    cbindgen = pick_bin(tc, ["cbindgen/cbindgen"], "cbindgen")
    nasm = pick_bin(tc, ["nasm/nasm"], "nasm")
    node = pick_bin(tc, ["node/bin/node"], "node")
    pkgconf = find_exec_under(tc / "pkgconf", ("pkgconf", "pkg-config")) or shutil_which("pkg-config")
    sysroot = str(tc / "sysroot-x86_64-linux-gnu")
    profdata = pick_bin(tc, ["merged.profdata"], "merged.profdata")
    jarlog = pick_bin(tc, ["en-US.log"], "en-US.log")

    if args.rung == 0:
        lto_lines = [
            "ac_add_options --enable-lto=cross,thin",
            "export MOZ_THINLTO_JOBS=4",
            "export MOZ_THINLTO_IMPORT_LIMIT=50",
        ]
    elif args.rung == 1:
        lto_lines = [
            "ac_add_options --enable-lto=cross,thin",
            "export MOZ_THINLTO_JOBS=1",
            "export MOZ_THINLTO_IMPORT_LIMIT=10",
        ]
    elif args.rung == 2:
        lto_lines = [
            "ac_add_options --enable-lto=thin",
            "export MOZ_THINLTO_JOBS=2",
            "export MOZ_THINLTO_IMPORT_LIMIT=20",
        ]
    else:
        lto_lines = ["ac_add_options --disable-lto"]

    path_dirs = [
        str(tc / "clang/bin"),
        str(tc / "rustc/bin"),
        str(tc / "node/bin"),
        str(tc / "cbindgen"),
        str(tc / "nasm"),
        str(pathlib.Path(pkgconf).parent),
    ]
    terser_bin = find_exec_under(tc / "terser", ("terser",))
    if terser_bin:
        path_dirs.append(str(pathlib.Path(terser_bin).parent))

    rendered = "\n".join([
        base_txt,
        "",
        isa_txt,
        "",
        f"mk_add_options MOZ_OBJDIR={objdir}",
        f"ac_add_options --with-sysroot={sysroot}",
        "",
        "# Pinned Taskcluster toolchains",
        f'export CC="{clang}"',
        f'export CXX="{clangxx}"',
        f'export AR="{ar}"',
        f'export NM="{nm}"',
        f'export RANLIB="{ranlib}"',
        f'export LLVM_PROFDATA="{llvm_profdata}"',
        f'export CLANG_PATH="{clang}"',
        f'export RUSTC="{rustc}"',
        f'export CARGO="{cargo}"',
        f'export CBINDGEN="{cbindgen}"',
        f'export NASM="{nasm}"',
        f'export NODEJS="{node}"',
        f'export PKG_CONFIG="{pkgconf}"',
        f'export PATH="{":".join(path_dirs)}:$PATH"',
        f'export MOZ_FETCHES_DIR="{tc}"',
        "",
        f"# LTO / PGO (fallback rung {args.rung})",
        *lto_lines,
        "ac_add_options --enable-profile-use=cross",
        f'ac_add_options --with-pgo-profile-path="{profdata}"',
        f'ac_add_options --with-pgo-jarlog="{jarlog}"',
        "",
    ])

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rendered)
    print(f"Wrote {out} (isa={args.isa}, rung={args.rung}, objdir={objdir})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
