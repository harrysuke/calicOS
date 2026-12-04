# calicOS

A Debian 13 ("trixie") derivative with GNOME 48, built from a git repository
rather than from a remastered ISO.

**This repository is the operating system.** The ISO is a build artifact: it is
produced from these files, never edited by hand, and always disposable.

```
docs/00-architecture-review.md   why the project is shaped this way (decisions D1-D10)
docs/01-build-environment.md     how to build it, and how to test it
```

## What it is

| | |
|---|---|
| Base | Debian 13 trixie, amd64 only |
| Desktop | GNOME 48 on Wayland, GDM, PipeWire |
| Kernel | Debian's signed 6.12 LTS (keeps Secure Boot working) |
| Installer | Calamares, with calicOS branding |
| Updates | Debian's own repositories plus a small `calicos` overlay (model D4) |
| Release | `calicOS 1.0 "Aegean"` |

## Layout

```
auto/config      every lb config argument, one per locked decision
config/          live-build configuration: the build, in files
  package-lists/ what ships in the rootfs
  hooks/live/    chroot and binary stage hooks
  includes.binary/  staged artwork for the ISO's own boot menu
packages/        source for the five calicos-* .debs
branding/        design source: wallpapers, mark, themes, installer artwork
tools/           asset generation and static checks
ci/              container definition, build script, ISO verifier
```

`branding/` holds the sources; `tools/gen-assets.py` derives every PNG from
code, so artwork is reviewable and reproducible instead of being an opaque
binary nobody can regenerate.

## Building

Linux required. On Windows, use a Linux VM or the GitHub Actions workflow —
`ci/build.sh` is the only entry point either way.

```sh
make check     # static checks, no root, ~2 s
make debs      # the five calicos-* packages, ~1 min
make iso       # the bootable image, ~40 min, needs root
make vm        # boot the result under UEFI in QEMU
```

Inside the pinned container:

```sh
docker build -t calicos-build ci/
docker run --rm -v "$PWD":/build -w /build calicos-build ci/build.sh
```

A reproducible release build pins the package set to a snapshot:

```sh
CALICOS_SNAPSHOT=20261201T000000Z sudo -E sh ci/build.sh
```

## Verifying a build

`ci/verify-iso.sh` opens the ISO, extracts the squashfs and asserts that the
image really is calicOS: the identity files, the branding packages, the boot
theme, both bootloaders, and that no Debian logo survived. It is the automated
half of the trademark requirement.

## The two rules that keep this honest

1. **Customisation is a package, not an edit.** Anything a user can see lives in
   `calicos-branding` or `calicos-defaults` and arrives through `apt upgrade`.
   The only exceptions are the five identity files owned by `base-files`, and
   those are installed through `dpkg-divert` so upgrades cannot revert them.
2. **The package list is the OS definition.** `packages/calicos-meta/debian/control`
   is the answer to "what is in calicOS". Changing that file changes the product.

## Licence

calicOS packaging and artwork: MIT / CC0-1.0. Debian packages keep their own
licences. calicOS is an independent derivative and is not produced, endorsed or
supported by the Debian Project.
