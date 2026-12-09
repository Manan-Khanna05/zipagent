# ZipAgent

Extract huge archives in place. The archive shrinks as its files are extracted, so
you only need free space for the output, not for the output and the
archive.

This package installs the `zipagent` command line tool, built from the
same source as the other downloads, with RAR support, for Linux (x86_64
and aarch64, glibc and musl), macOS (Intel and Apple Silicon) and Windows
(x64). There is no Python module to import.

```sh
pipx install zipagent
# or
uv tool install zipagent
# or, in a virtual environment
pip install zipagent
```

Then:

```sh
zipagent check game.zip      # will it fit? Changes nothing
zipagent extract game.zip    # extract in place
zipagent --help
```

`extract` removes the archive as it extracts it, after asking. Add
`--keep-archive` to keep it, which then needs free space for the archive
and every extracted file.

It reads ZIP, 7z, tar, `.tar.gz`, `.tar.bz2`, `.tar.xz`, `.tar.zst`, RAR
volume sets and split archives. It checks that the extraction will fit
before it changes anything, and can be stopped or crash at any moment and
pick up where it left off.

The desktop app, the installers and the other ways to install are on
[zipagent.dev](https://zipagent.dev) and in the
[README](https://github.com/Manan-Khanna05/zipagent#installation).

## License

MIT or Apache-2.0, at your option. RAR support uses UnRAR's source under
its own license, included in the package as `LICENSE-UNRAR`.
