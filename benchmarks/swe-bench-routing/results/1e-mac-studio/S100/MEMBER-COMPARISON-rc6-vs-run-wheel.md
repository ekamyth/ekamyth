# Run 1e: the public 0.1.37rc6 wheel vs the internal wheel the run used (maintainer-reported member comparison, 2026-12-04)

**Provenance limit:** the internal wheel is not published, so this comparison cannot be verified from this package. It is the
maintainers' record of how the two wheels were compared.

- Public: `ekamyth-0.1.37rc6-py3-none-any.whl`, sha256 `013b0a740f449b9d540b98ee2e29757459cc8c75e28a042abeff2ca2a9335796`,
  build commit `0769e81fe33b32bafeec4d2e5375920f0d48b509`.
- Run 1e: an internal wheel labelled `0.1.37rc5`, sha256 `db858fdee87da5653c9148ad5b4fa6dd3b574127837b229057efcb25889833f2`,
  build commit `cd3d9bde3937443d0f13e61c3ab8969a0f63618e` (the running proxy reported this commit before run 1e started).

Method: both wheels hashed, unpacked, and every member compared (`diff -rq`); the same file list in both (RECORD paths equal after
normalising the version and the web bundle's content-hashed file name). All 9 differences, each read:
1. `hero/__init__.py`: one line, the version string (`0.1.37rc5` → `0.1.37rc6`).
2. `hero/_build_commit.py`: one line, the build commit (profile "preview" in both).
3. `hero/surface_acceptance.json`: 26 of 131 values, all of them a per-record acceptance label and the build commit; nothing else.
4. `desktop/hero-app-dist/build-projection.json`: the build commit only.
5. `desktop/hero-app-dist/index.html`: the web bundle's file name only.
6–7. `desktop/hero-app-dist/assets/index-*.js`: the same size (1,197,755 bytes); one difference, the embedded build commit, which
   renames the content-hashed file.
8–9. the `dist-info` directory: METADATA differs only in `Version:`; entry points identical; RECORD lists the same files.

Every other member was byte-identical. On that comparison, no program logic differs; only version labels and build stamps do.
