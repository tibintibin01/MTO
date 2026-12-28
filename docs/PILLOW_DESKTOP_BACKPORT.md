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
