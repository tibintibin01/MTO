# v2.1.35 desktop: Pillow build verification

This is a private build input, not a server patch or an installer. The
runtime and development lockfiles still describe the official Pillow
13.0.0 distribution. Do not suppress the finding in those files, install
the private copy system-wide, or distribute the test executable.

The upstream [advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
affects ImageMath. The desktop does not need it: Treasury.spec excludes
both PIL.ImageMath and PIL._imagingmath. Check the packaged Python and
native archives as well as the build inputs.

## Rebuild in a new directory

Use the project's hash-locked development environment, CPython 3.11 x64
on Windows, and a new short output path outside the checkout:

```powershell
python -I -B scripts/pillow_backport.py --output ..\private-pillow-build
```

The builder checks both locks, downloads hash-pinned PyPI source and
wheel bytes, the Windows Zig 0.14.1 archive, and two files at the
[Pillow fix](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08).
For offline use, pass `--cache PATH` with the archives at its root and
the two upstream files in `verified-upstream`. Files absent from the cache
are fetched by HTTPS. Existing output directories are rejected.

Only the division/modulo change is applied. The base, upstream and
resulting C file each have an independent SHA-256 check. The helper
retains the original package metadata and licenses, updates the replaced
extension's RECORD entry, and imports it from the isolated site directory.
It requires all 26 pinned upstream tests, including the regression case.
The build evidence is `backport.json` alongside `site`. Native binary
hashes identify individual builds, not a guarantee of identical builds.

Use a successful fresh build, not the presence of a prior report, as
evidence. Release authorization still requires the normal project checks,
verified tagged source, and review of the actual frozen client. Replace
this temporary process with the official fixed release and updated locks
when available.

## Desktop-only release check

On PR 45, its master build and the v2.1.35 tag push, the desktop check
runs pip-audit in strict mode on both hash-locked graphs. It retains the
original finding and validates the complete applicable package list and
the reviewed lock contents. Only CVE-2026-137940 with its exact advisory
alias on Pillow 13.0.0 and no listed fix can proceed to the native build.
Any other result, including a published fix, requires review. The
Windows package step additionally requires a clean immutable release,
checks the source paths selected by PyInstaller, and inspects the frozen
archives. Keep the raw reports and backport proof in
`build/desktop-audit` with the private build evidence. Start with a clean
worktree; the gate will not reuse an existing evidence directory.

This approval does not cover the stock Python environment, a municipal
server, another release or a deployment workflow dispatch. The tag push
validates source only. A v2.1.35 deployment dispatch fails before build.
