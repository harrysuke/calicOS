# calicOS — Build Environment

**Status:** Active — supersedes the build sections of doc 00
**Doc ID:** 01
**Depends on:** `00-architecture-review.md` (decisions D1–D10, findings F1–F12)
**Scope:** The host, the container, the pinned package set, the exact `lb config`
invocation, and the test matrix. Ends at the first real milestone: one command
produces a bootable, *unbranded* calicOS ISO that reaches a GNOME login prompt
in QEMU.

---

## 1. What this document is for

Doc 00 settled the architecture. This document settles the machine that
produces it, because the build host is where reproducibility is won or lost:
if the ISO depends on what happened to be installed on your laptop, the repo is
not the OS, your laptop is.

Three properties are being bought here, in this order:

1. **Repeatable** — the same commit yields the same ISO on any day (F7).
2. **Isolated** — the host contributes nothing to the image.
3. **Cheap to iterate** — a branding change costs a minute, not forty.

Property 3 is why the pipeline is split: `make debs` builds only the five
`calicos-*` packages, and that is where 90% of the work happens.

---

## 2. The build host

`live-build` is a shell harness around `debootstrap`, `chroot`, `mksquashfs`
and `xorriso`. It must run as **root**, on **Linux**, on a filesystem that
supports device nodes and bind mounts. There is no way around this and no
useful Windows-native path.

| Resource | Minimum | Comfortable | Why |
|---|---|---|---|
| Disk | 60 GB | **100 GB** | ~4 GB chroot + ~3 GB squashfs + ~3 GB ISO + package cache + the previous build you are comparing against (F9) |
| CPU | 4 cores | **8 cores** | `mksquashfs` and `zstd` saturate every core you give them |
| RAM | 8 GB | **16 GB** | `mksquashfs` buffers heavily; under 8 GB it starts swapping and the build time doubles |
| OS | Debian 12+ / Ubuntu 22.04+ | **Debian 13 trixie** | the container pins this anyway |

Expected wall time on 8 cores / NVMe: **35–45 minutes** for a cold build,
**~15 minutes** with the package cache warm.

### 2.1 On Windows

The project owner is on Windows, so this needs stating plainly. Three routes,
in order of preference:

| Route | Setup | Iteration speed | Verdict |
|---|---|---|---|
| **GitHub Actions** (`.github/workflows/build.yml`) | none | push → ~50 min, artifacts downloadable | ✅ **Use this as the primary build.** It is the same script, it is free, and it produces an auditable artifact per commit |
| **Linux VM** (VirtualBox / Hyper-V / VMware, Debian 13 netinst) | ~1 hour once | local, full speed with nested KVM off | ✅ Use for debugging a failing build |
| WSL2 | ~15 min | good, but `live-build` inside WSL2 is unsupported by Debian | ⚠️ works often, breaks occasionally; not for release builds |

Do not attempt to build on a Windows filesystem mounted into a Linux
environment (`/mnt/c`). `chroot` needs device nodes, symlinks and case-sensitive
paths; a 9p/drvfs mount will fail in confusing ways. Keep the tree on a Linux
filesystem.

---

## 3. The build container

`ci/Dockerfile` is the entire build environment: `debian:trixie` plus the tools
below. Nothing from the host is visible to the image.

```sh
docker build -t calicos-build ci/
docker run --rm -v "$PWD":/build -w /build calicos-build ci/build.sh
```

The packages that matter, and why each one is there:

| Package | Needed for |
|---|---|
| `live-build` | the build itself |
| `debootstrap` | stage 1: the chroot |
| `xorriso` | stage 3: the ISO |
| `squashfs-tools` | stage 2: `mksquashfs` |
| `grub-pc-bin`, `grub-efi-amd64-bin`, `grub-common` | `grub-mkimage` for the BIOS and UEFI boot paths |
| `isolinux`, `syslinux-common`, `syslinux-utils` | the BIOS boot menu |
| `dosfstools`, `mtools` | the FAT EFI System Partition image |
| `debhelper`, `dpkg-dev`, `fakeroot` | building the five `calicos-*` packages |
| `python3`, `python3-pil`, `python3-numpy` | regenerating artwork from `tools/gen-assets.py` |
| `gpg` | signing the ISO (release builds) |

`--privileged` is not required. Default Docker capabilities are enough for
`mount --bind` and `chroot` on a Linux host.

---

## 4. Pinning the package set

**The problem.** `deb.debian.org` is a moving target. A build on 2026-12-04 and
a rebuild of the same commit on 2027-03-01 produce different ISOs — different
package versions, sometimes a different kernel ABI — and nobody can tell which
difference caused the bug report.

**The mechanism.** `snapshot.debian.org` archives every Debian mirror state,
addressable by timestamp:

```
http://snapshot.debian.org/archive/debian/20261201T000000Z/
http://snapshot.debian.org/archive/debian-security/20261201T000000Z/
```

`auto/config` uses these as the bootstrap and chroot mirrors when
`CALICOS_SNAPSHOT` is set, and the live mirrors when it is not.

**Two consequences that are easy to get wrong:**

1. Snapshot Release files have expired `Valid-Until` dates. apt refuses them
   unless told otherwise, so the config passes
   `-o Acquire::Check-Valid-Until=false`. Without this the build dies at the
   first `apt-get update` with `Release file is expired`.
2. **The snapshot URL must not reach the installed system.** A user who installs
   from a pinned ISO still needs today's security archive, not a frozen copy of
   it. `--mirror-binary` therefore always points at `deb.debian.org`, and
   `config/hooks/live/0100-calicos-sources.hook.chroot` rewrites the image's
   sources unconditionally so that this holds even if live-build changes which
   mirror it bakes in.

**The cost.** snapshot.debian.org is slow — roughly 1–3 MB/s. A pinned build
takes 2–3 hours instead of 40 minutes. That is the correct trade for a release
and the wrong one for development, which is why the pin is opt-in:

```sh
make iso                                        # development: live mirrors
CALICOS_SNAPSHOT=20261201T000000Z make iso       # release: reproducible
```

Record the timestamp you used in the release notes. That string plus the commit
hash is the complete recipe for the image.

---

## 5. The `lb config` invocation

`auto/config` is the single source of truth. Every flag traces to a
decision in doc 00; the table below is the contract between the two documents.

| Flag | Value | Decision / finding |
|---|---|---|
| `--distribution` | `trixie` | D1 |
| `--architectures` | `amd64` | D9 (halves the test matrix) |
| `--binary-images` | `iso-hybrid` | boots from USB and from optical media |
| `--archive-areas` | `main contrib non-free-firmware` | **F5** — without `non-free-firmware` the ISO boots in QEMU and has no Wi-Fi on a real laptop |
| `--debian-installer` | `false` | D7 — Calamares replaces d-i, so d-i is not embedded |
| `--bootloaders` | `syslinux,grub-efi` | F11 — BIOS *and* UEFI must both work |
| `--bootappend-live` | `boot=live components quiet splash loglevel=3` | `splash` is what activates Plymouth |
| `--firmware-binary` | `true` | firmware inside the ISO's initramfs, for USB/network installs (F5) |
| `--firmware-chroot` | `false` | firmware packages still land in the rootfs; this only controls the initramfs copy |
| `--chroot-squashfs-compression-type` | `zstd` | ~30% faster decompression at boot than xz for ~5% larger image |
| `--apt-recommends` | `true` | GNOME is assembled from recommends; disabling it produces a broken desktop |
| `--apt-indices` | `false` | no `apt update` cache in the image; saves ~50 MB and is regenerated on first use |
| `--iso-application` / `--iso-volume` | `calicOS` / `CALICOS_1_0` | F6 — the medium must not identify as Debian |
| `--keyring-packages` | `debian-archive-keyring` | apt must be able to verify Debian's own archive inside the chroot |

### 5.1 Why there is no `--packages-lists calicos-meta`

Doc 00 §6 sketches `--packages-lists calicos-meta`, which is conceptually right
but not how live-build installs a package that only exists locally.

The local packages are built by `ci/build.sh`, copied into
`config/packages.chroot/`, and installed by live-build in the same `apt`
transaction as the package lists. `config/package-lists/calicos.list.chroot`
names `calicos-meta` explicitly, so the metapackage and its dependencies are
resolved together with everything else, and apt sees the local `.debs` as
available candidates.

The list also names the other four `calicos-*` packages individually. That is
deliberate duplication: if `calicos-branding` fails to build, the build should
fail loudly rather than produce an image that boots and still looks like Debian.

### 5.2 Layout deltas against doc 00 §5

Two paths moved, for mechanical reasons. Recorded here so the two documents do
not quietly disagree:

| Doc 00 §5 | Actual | Why |
|---|---|---|
| `config/auto/config` | `auto/config` | live-build executes `auto/config` from the **build root**; a copy inside `config/` is ignored, and the build silently falls back to `testing` |
| `hooks/chroot/`, `hooks/binary/` | `config/hooks/live/*.hook.chroot`, `*.hook.binary` | `live-build` only executes hooks from inside `config/`; a top-level `hooks/` directory would be dead weight |
| `config/packages.chroot` implied by `--packages-lists calicos-meta` | `config/packages.chroot/` holds the built `.debs`, and the list names `calicos-meta` | see §5.1 |

`branding/` stays at the repository root, as doc 00 intended: it is design
source, not build input, and `tools/stage-branding.sh` copies it into the
package tree at build time so the same PNG is never committed twice.

---

## 6. What a successful build produces

```
out/
├── calicos-1.0-amd64.iso            ~3.0 GB   the artifact
├── calicos-1.0-amd64.iso.sha256               published alongside it
├── calicos-1.0-amd64.iso.asc                  GPG signature (release only)
├── calicos-1.0-manifest.txt                   dpkg -l of the chroot
└── debs/                                      the five packages, for the overlay repo
```

`calicos-1.0-manifest.txt` is not decoration. It is the only way to answer
"which version of OpenSSL was in the image that a user reported a bug against",
and it is generated from the chroot's dpkg database before the chroot is
deleted.

The build is not finished when the ISO exists — it is finished when
`ci/verify-iso.sh` passes. That script extracts the squashfs and asserts the
identity files, the branding packages, the boot theme, both bootloaders, and
the absence of Debian artwork. It is the automated half of F6.

---

## 7. The test matrix

Live boot catches about 20% of the bugs. The other 80% appear after the
installer writes to disk (F11). Minimum matrix — all four cells, every release:

| # | Firmware | Path | What it proves |
|---|---|---|---|
| 1 | BIOS (SeaBIOS) | live boot | syslinux menu, initramfs, live-config |
| 2 | UEFI (OVMF, SB off) | live boot | grub-efi chain, ESP image |
| 3 | UEFI (OVMF, **SB on**) | live boot | D6 — the signed shim still validates |
| 4 | UEFI | install → first boot → `apt upgrade` | Calamares, GRUB on the target, branding in the *installed* system, unattended-upgrades |

### 7.1 Commands

```sh
# 1. BIOS
qemu-system-x86_64 -machine q35 -m 4096 -smp 4 -enable-kvm -cpu host \
  -drive file=out/calicos-1.0-amd64.iso,media=cdrom,readonly=on \
  -boot order=d -vga std

# 2. UEFI, Secure Boot off
qemu-system-x86_64 -machine q35 -m 4096 -smp 4 -enable-kvm -cpu host \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file=/tmp/OVMF_VARS.fd \
  -drive file=out/calicos-1.0-amd64.iso,media=cdrom,readonly=on \
  -boot order=d -vga virtio

# 3. UEFI, Secure Boot ON (the one that matters)
cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd /tmp/OVMF_VARS_SB.fd
qemu-system-x86_64 -machine q35 -m 4096 -smp 4 -enable-kvm -cpu host \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd \
  -drive if=pflash,format=raw,file=/tmp/OVMF_VARS_SB.fd \
  -drive file=out/calicos-1.0-amd64.iso,media=cdrom,readonly=on \
  -boot order=d -vga virtio
```

Cell 4 needs a writable disk, which is where the real bugs live:

```sh
qemu-img create -f qcow2 /tmp/calicos-target.qcow2 25G
qemu-system-x86_64 -machine q35 -m 4096 -smp 4 -enable-kvm -cpu host \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file=/tmp/OVMF_VARS.fd \
  -drive file=/tmp/calicos-target.qcow2,if=virtio \
  -drive file=out/calicos-1.0-amd64.iso,media=cdrom,readonly=on \
  -boot order=d -vga virtio
```

`-enable-kvm` requires `/dev/kvm`. Without it the install takes ~40 minutes
instead of ~5; drop the flag and be patient rather than assume a hang.

### 7.2 First-boot checklist

Walk this list on cell 4 and write down the answer to each line. These are the
failures that look like "it works" until a user finds them:

- [ ] Plymouth splash shows the calicOS mark and the rising tide (not text mode)
- [ ] GRUB menu says **calicOS**, not Debian, and has the theme
- [ ] GDM background is the calicOS dark sea; the logo is the calicOS mark
- [ ] After login: dark wallpaper, Papirus-Dark icons, blue accent, Inter font
- [ ] `cat /etc/os-release` → `ID=calicos`
- [ ] `calicos-info` prints a build id and `firmware UEFI (Secure Boot: enabled)`
- [ ] `apt update` succeeds and lists the calicos repo only if it exists
- [ ] `dpkg -l calicos-branding` is installed — the branding came from the
      *package*, not from a file that only existed in the live rootfs (F11)
- [ ] `/usr/share/applications/calicos-installer.desktop` is **gone**
- [ ] Wi-Fi works on real hardware, not just in QEMU (F5 — QEMU proves nothing here)
- [ ] `systemctl status unattended-upgrades` is active

---

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Release file ... is expired` | snapshot Release dates | `-o Acquire::Check-Valid-Until=false` (already in `auto/config`) |
| `grub-mkimage: not found` during `lb binary` | `grub-efi-amd64-bin` missing from the chroot | it arrives via `calicos-meta` → `grub-efi-amd64-signed`; check the package list |
| ISO boots to an `(initramfs)` prompt | `live-boot` not in the initramfs | `--initramfs live-boot`, or the cleanup hook's `update-initramfs` did not run |
| Plymouth never appears, only text | theme installed after the initramfs was built | the chroot hook rebuilds it last; verify `plymouth-set-default-theme -l` inside the chroot |
| GNOME boots with Debian wallpaper | `dconf update` did not run, or `picture-uri` path is wrong | `dconf read /org/gnome/desktop/background/picture-uri-dark` |
| `apt update`: `NO_PUBKEY` | `calicos.sources` enabled without a keyring | `Enabled: no` until `branding/keys/` has a real key |
| Calamares shows default branding | `branding.desc` YAML error | run `calamares -d` and read the branding warnings |
| Installer still in the menu after install | `calicos-firstboot.service` did not run | `systemctl status calicos-firstboot`, check its `ConditionPathExists` |
| Build dies at 95% in `lb binary_iso` | out of disk | 100 GB, not 50 (F9) |

---

## 9. Verification status of this document

Being explicit about what has been proven, since a build document that has never
produced a build is a liability:

| Claim | Status |
|---|---|
| `auto/config` flag set is complete and internally consistent | **verified** — `lb config` now applies it (trixie, `non-free-firmware`, both bootloaders) |
| Package `debian/` trees are structurally valid (`control`, `changelog`, `rules`, `install`, `source/format`) | **verified** by `tools/check.sh` |
| Every maintainer script and hook is valid POSIX `sh` | **verified** by `sh -n` |
| `calicos-welcome` and `tools/gen-assets.py` compile | **verified** by `python3 -m py_compile` |
| Artwork regenerates deterministically | **verified** — fixed RNG seed, byte-identical output |
| The ISO boots to GNOME | **not yet** — this is the milestone this document exists to reach |

The first real build is therefore the acceptance test for §5. Expect one round
of fixing: a missing package in the list, or a flag that live-build renamed
between versions. Both are cheap. Nothing in the architecture should need to
move.

---

## 10. What comes next

Once cell 1 of the matrix reaches a login prompt, the sequence is:

1. **`02-installer.md`** — Calamares: the module sequence, partition defaults,
   `efiBootLoaderId`, and the post-install purge of live-only packages.
2. **`03-updates.md`** — the overlay repo: aptly layout, signing, and the
   unattended-upgrades policy that `calicos-defaults` already ships.
3. **`04-branding.md`** — already substantially implemented in
   `calicos-branding` and `calicos-defaults`; the doc records the GNOME 48
   decisions from doc 00 §9 as built.
4. **`05-release.md`** — GPG-signed ISO, checksum publication, download page,
   and the bug-report procedure required by D8.
