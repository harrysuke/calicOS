# calicOS — Architecture Review & Decision Record

**Status:** Decisions locked 2026-12-04 — see §7 and §10
**Doc ID:** 00
**Audience:** project owner (build engineer)
**Scope:** Reviews the proposed architecture (Debian respin via Cubic) before any build work starts. Produces the decision log that all later design docs depend on.

---

## 1. Verdict

The plan is **fundamentally sound**. The five-layer model is correct, the
`debootstrap → chroot → squashfs → xorriso → VM test` pipeline is exactly how
Debian-derived images actually get made, and choosing to respin an existing
distribution instead of going the LFS route is the right call for a project
whose goal is "ship a branded OS quickly."

But the plan has **one structural flaw and three practical gaps** that will
hurt later if not fixed now:

| # | Issue | Impact if ignored |
|---|-------|-------------------|
| Structural | **Cubic is the wrong tool for a Debian base** — it is an interactive GUI remaster for Ubuntu ISOs | Builds are undocumented mouse-clicks; you cannot rebuild v1.1 from v1.0, cannot CI, cannot review a diff |
| Gap | **No update/distribution story** — respins have no defined path for users to receive security patches | Every CVE means "reinstall from a new ISO"; the OS is a demo, not a product |
| Gap | **Branding treated as chroot edits** rather than as versioned packages | Branding and logic drift apart; you can never rebase onto a new Debian point release cleanly |
| Gap | **`non-free-firmware` absent from the layer model** — since Debian 12 firmware was split out of `main` | ISO boots in a VM, then has no Wi-Fi/Ethernet on real hardware. The classic respin failure |

Everything else in the plan is either correct or a tuning parameter. Details below.

---

## 2. What the plan gets right (keep these)

1. **Respin over from-scratch.** Inheriting Debian's security team (≈ thousands of
   CVEs/year handled for you) is worth more than any kernel compile. Your
   "Maintenance Burden" trade-off is correctly identified and correctly resolved.
2. **The five-layer decomposition.** Kernel / libc+toolchain / bootloader+init /
   package manager / display stack is the right mental model and maps cleanly
   onto Debian packages (§4).
3. **Test in a VM before bare metal.** Non-negotiable and correctly sequenced.
4. **Generic kernel for shareability.** Correct instinct; see F4 for the
   Secure Boot consequence you have not accounted for.

---

## 3. Findings

Severity: **Critical** = changes the architecture · **High** = will bite in
weeks · **Medium** = will bite in months · **Low** = polish.

### F1 — Cubic is an Ubuntu tool; your base is Debian · **Critical**

Cubic is developed against Ubuntu and is described by its own maintainers as a
*Custom Ubuntu ISO Creator*. Its workflow is: pick an ISO → GUI unpack → drop
into an interactive chroot → click through a wizard → get an ISO. Three
consequences:

- **It is not reproducible.** The build logic lives in your shell history, not
  in a file. Six weeks later you cannot answer "what did I change between 1.0
  and 1.1?"
- **It does not survive a base upgrade.** Cubic remasters *one specific ISO*.
  When Debian 13.7 ships, you do not "rebuild" — you start over from a new ISO
  and redo the clicks.
- **No CI.** A GUI wizard cannot run in a container on a push.

**Recommendation:** invert the roles.

| Phase | Tool | Purpose |
|---|---|---|
| Prototype (days 1–3) | **Cubic** | Fast feedback. Learn what the chroot needs to contain. Throw the artifact away. |
| Production (day 4+) | **`live-build`** (Debian's own live-image builder, used for official Debian live ISOs) | Declarative, text-based, git-tracked, containerizable, reproducible. |

The important part: **the customization logic must live in artifacts that both
tools consume** — `.deb` packages and shell hooks. Then Cubic is just a viewer,
and switching to `live-build` is a re-plumbing job, not a rewrite.

> Do not delete Cubic from the plan — demote it from "the build system" to
> "the REPL".

### F2 — Branding must be packages, not chroot edits · **Critical**

The instinct with a chroot is to `cp` your wallpaper to `/usr/share/backgrounds`
and edit `/etc/skel/.config/...` by hand. This is the trap. Hand-edited rootfs
state is:

- invisible to `dpkg` (so `apt upgrade` can silently revert it, or a package
  install can overwrite it with no conflict warning);
- impossible to diff between releases;
- impossible to push to *already-installed* systems.

**Recommendation:** every customization becomes a first-class package, built
from this repo:

| Package | Contains |
|---|---|
| `calicos-branding` | logos, wallpapers, Plymouth theme, SDDM theme, Plasma global theme, `/etc/os-release`, `/etc/issue`, `/etc/lsb-release`, GRUB theme |
| `calicos-defaults` | dconf/gsettings overrides, `/etc/skel`, apt config, sysctl, systemd presets |
| `calicos-meta` | metapackage = the "app list". This is your OS definition, in one file |
| `calicos-welcome` | first-boot app (your custom utility) |
| `calicos-archive-keyring` | your repo's GPG key |

`calicos-meta` is the highest-leverage file in the project: it is the literal
answer to "what is in calicOS", it is diffable, and it makes the ISO build a
one-liner (`--packages-lists calicos-meta`).

### F3 — No update path defined · **Critical**

Your plan stops at "flash to USB." It does not answer: *how does a user who
installed calicOS 1.0 get the OpenSSL patch that Debian publishes next month?*

Three viable models. Pick one now, because it determines the repo layout:

| Model | How | Cost | Verdict |
|---|---|---|---|
| **A. Inherit + overlay** (recommended) | Users keep Debian's `trixie` + `trixie-security` sources; you add one `calicos` repo for your own packages | One small repo; you only patch what you wrote | ✅ Sustainable |
| B. Reinstall per release | New ISO every N months | Zero infra, terrible UX | ❌ Demo only |
| C. Full snapshot pinning | Freeze to a `snapshot.debian.org` timestamp, mirror everything yourself | You become a distro maintainer | ⚠️ Only for appliances/kiosks |

Model A is why F2 matters: if branding is a package in *your* repo, a user who
installs v1.0 gets your v1.2 branding with `apt upgrade` — no reinstall.

Infrastructure: `aptly` or `reprepro` + a static HTTPS host (S3/Cloudflare R2/
GitHub Pages with a signed `Release` file). Small enough to be free.

### F4 — Custom kernel is the wrong default, and it breaks Secure Boot · **High**

Use Debian's `linux-image-amd64` (6.12 LTS on trixie). Reasons: DKMS modules
built against the distro ABI keep working, firmware packages match, and you
inherit kernel security updates with zero effort.

The consequence your plan misses: **Debian's kernel is signed through a
Microsoft-signed `shim`.** The moment you compile your own kernel — or even
rebuild the Debian config — that chain breaks and the machine will refuse to
boot with Secure Boot on. Repairing it means either:

- enrolling your own key via **MOK** (interactive, per-machine, ugly for
  end users), or
- submitting your own `shim` to Microsoft's UEFI CA (money + months of queue).

**Recommendation:** Debian signed kernel for v1. If you later need a trimmed
kernel, ship it as an *optional* package and document "disable Secure Boot" —
do not make it the default on a distro you hand to other people.

Also: a hand-trimmed kernel saving ~1.5 s of boot time is invisible next to a
15 s Plymouth + 20 s Plasma startup. Spend the effort on the splash, not `make
menuconfig`.

### F5 — `non-free-firmware` is missing · **High**

Since Debian 12, firmware lives in a separate archive area. A respin built
without it installs cleanly in QEMU (which emulates hardware needing no
firmware) and then has **no Wi-Fi and often no Ethernet** on a real laptop.

Fix is one flag plus one package list:

```
--archive-areas "main contrib non-free-firmware"
--firmware-chroot false
# and in the package list:
firmware-linux  firmware-iwlwifi  firmware-realtek  firmware-atheros  firmware-amd-graphics
```

Add `--firmware-binary true` if you want firmware injected into the ISO's
initramfs (needed for USB/network installs on some hardware).

### F6 — Debian trademark compliance · **High** (release-blocking, D8 = public)

You may not ship an image that still presents itself as Debian. Debian's
trademark policy requires a derivative to be **clearly distinguishable** and
forbids using the Debian name/logo as if the image were official.

Concretely, the respin must rewrite:
`/etc/os-release` (and `/usr/lib/os-release`), `/etc/lsb-release`, `/etc/issue`,
`/etc/issue.net`, `/etc/debian_version`, the GRUB menu title, the Plymouth
theme, the installer's branding, and remove `/usr/share/pixmaps/debian-logo.png`
+ the `desktop-base` package's Debian artwork. Also change the apt `Release`
origin so users can tell your repo from Debian's.

This is boring, and it is the #1 reason hobby respins get a takedown request.
Bundle it all into `calicos-branding` (F2) and it becomes free.

### F7 — Reproducibility and CI · **Medium**

Pin `snapshot.debian.org` timestamps so that a build on 2026-12-04 and a rebuild
on 2027-03-01 produce the same package set. Without pinning, "rebuild the ISO"
silently means "rebuild with a different OS."

Build inside a container (`debian:trixie`) so the host OS never contaminates the
image. Record the artifact SHA256 and the manifest (`dpkg -l` dump) alongside
each ISO.

### F8 — Installer choice is undecided · **Medium**

Two options:

- **`debian-installer` in live mode** (`--debian-installer live`) — free with
  live-build, ugly, fully supported, zero branding work.
- **Calamares** (`calamares` + `calamares-settings-debian`) — modern GUI, what
  users expect, brandable via a `branding/calicos/` dir. More moving parts.

Recommendation: **Calamares**, because a branded OS with a 1990s installer is a
contradiction. Budget half a day for branding it.

### F9 — Disk sizing is under-spec'd · **Low-Medium**

50 GB is enough for one build and nothing else. A trixie + Plasma live build
needs ~4 GB chroot + ~3 GB squashfs + ~3 GB ISO, and `live-build` keeps a
package cache. Provision **100 GB, 8 cores, 16 GB RAM** (or 4 cores if you
accept ~25 min builds). Build in a VM so you can snapshot a known-good state.

### F10 — DE choice drives branding effort more than anything else · **Medium**

| DE | Branding friction | Size | Verdict for calicOS |
|---|---|---|---|
| **KDE Plasma 6.3** | Lowest — a Plasma *Global Theme* (`.tar.gz` look-and-feel) + SDDM theme + color scheme = cohesive brand in ~2 hours | ~2.2 GB | ✅ Best fit for "branded, quickly" |
| **GNOME 48** | Highest — theming is deliberately constrained; you end up shipping extensions that break each release | ~2.0 GB | ⚠️ **Chosen (D3)** — see §9 for mitigation |
| XFCE 4.20 | Low, but looks dated; X11-first | ~1.4 GB | ✅ If size/old-hardware is the goal |

Also: Wayland is default on trixie. Accept it; do not fight back to X11.

### F11 — Testing matrix must include the *installed* system · **Medium**

Live-boot testing catches 20% of bugs. The other 80% appear after Calamares
writes to disk: GRUB not installed to the right EFI path, `/etc/fstab` by UUID,
`calicos-branding` missing from the installed system because it was only in the
live rootfs, apt sources pointing at the ISO instead of the network.

Minimum matrix: **UEFI + BIOS × live boot + install + first boot + `apt
upgrade`**, in QEMU/KVM with OVMF for the UEFI leg.

### F12 — Respin drift · **Medium**

Without a single source of truth, the ISO in your Downloads folder becomes the
real project and the repo becomes a rumor. Mitigation: the repo in §5 *is* the
OS; the ISO is a build artifact, never edited by hand, always disposable.

---

## 4. The five layers, mapped to actual Debian 13 artifacts

Your layer model, resolved to concrete choices. This table is the contract
between this doc and the build docs.

| Layer | Your model | calicOS concrete choice | Package(s) |
|---|---|---|---|
| Kernel | compile with `menuconfig` | Debian signed generic 6.12 LTS + `linux-headers` | `linux-image-amd64`, `linux-headers-amd64` |
| libc / toolchain | glibc or musl | **glibc** (desktop, binary compat with .deb ecosystem) | `libc6`, `binutils`, `coreutils` (pulled by `base-files`/`essential`) |
| Bootloader | GRUB2 / systemd-boot | **GRUB2** (EFI + BIOS, signed) | `grub-efi-amd64-signed`, `grub-pc` |
| Init | systemd / OpenRC / runit | **systemd** (Plasma + PipeWire + NetworkManager all assume it) | `systemd`, `systemd-sysv` |
| Pkg manager | APT | **APT** + `non-free-firmware`; Flatpak as opt-in, not default | `apt`, `flatpak` |
| Display server | Wayland / X11 | **Wayland** (`XWayland` for legacy apps) | `plasma-workspace-wayland` |
| DE / compositor | Plasma / GNOME / XFCE | **KDE Plasma 6.3** (see F10) | `kde-plasma-desktop`, `sddm` |
| Audio | — | **PipeWire** (trixie default) | `pipewire`, `pipewire-pulse`, `wireplumber` |
| Network | — | **NetworkManager** | `network-manager` |
| Boot splash | Plymouth | **Plymouth** with custom theme | `plymouth`, `plymouth-themes` |
| Installer | — | **Calamares** | `calamares`, `calamares-settings-debian` |

---

## 5. Proposed repository layout

The repo is the OS. Each directory maps to one later design doc.

```
calicos/
├── docs/                     # this doc set
├── config/                   # live-build config (auto/config = lb config args)
├── packages/                 # source for calicos-* .debs
│   ├── calicos-branding/
│   ├── calicos-defaults/
│   ├── calicos-meta/
│   ├── calicos-welcome/
│   └── calicos-archive-keyring/
├── branding/                 # raw design assets: logos, wallpapers, plymouth,
│                             #   plasma look-and-feel, sddm theme, grub theme
├── installer/                # calamares branding + settings
├── hooks/                    # live-build hooks (chroot + binary stages)
│   ├── chroot/               # 0100-repo-key, 0200-branding, 0300-cleanup
│   └── binary/               # 0100-grub-title, 0200-isolinux
├── ci/                       # container build, snapshot pin, checksums
└── out/                      # build artifacts (gitignored)
```

---

## 6. Build pipeline (target state)

```
   debian:trixie container
            │
            ├─ lb config  ──────────► config/ (declarative, in git)
            │      distribution=trixie
            │      areas=main contrib non-free-firmware
            │      packages=calicos-meta
            │
            ├─ mmdebstrap / debootstrap  ──► chroot/  (~4 GB, pinned snapshot)
            │
            ├─ hooks/chroot/*  ──► install calicos-*.deb, apt clean, policy-rc.d
            │
            ├─ squashfs  ──► filesystem.squashfs  (xz/zstd)
            │
            ├─ hooks/binary/* ──► GRUB title, isolinux, ISO metadata
            │
            └─ xorriso  ──► calicos-1.0-amd64.iso  +  SHA256  +  manifest
                                    │
                                    ▼
                        QEMU/KVM: UEFI + BIOS
                        live boot → install → first boot → apt upgrade
```

---

## 7. Decision log

Locked 2026-12-04. Everything below is now a constraint on docs 01–07, not a proposal.

| ID | Decision | Options considered | **Locked** | Consequence |
|----|----------|--------------------|-----------|-------------|
| D1 | Base | trixie / bookworm | ✅ **Debian 13 trixie** | kernel 6.12 LTS, GNOME 48, security support to ~2030 |
| D2 | Build tool | Cubic / live-build / hybrid | ✅ **Hybrid** | Cubic for prototype only; live-build is the production build (§3 F1) |
| D3 | Desktop | Plasma 6 / GNOME 48 / XFCE | ✅ **GNOME 48** | branding strategy rewritten — see §9 |
| D4 | Update model | inherit+overlay / reinstall / snapshot-pin | ✅ **Inherit + overlay** | own `calicos` apt repo is mandatory; branding must be packages (§3 F2, F3) |
| D5 | Kernel | Debian signed / custom compile | ✅ **Debian signed generic** | do not ship a custom kernel — breaks Secure Boot (§3 F4) |
| D6 | Secure Boot | keep working / require SB off | ✅ **Keep working** | constrains D5; forces signed shim path |
| D7 | Installer | Calamares / debian-installer | ✅ **Calamares** | +0.5 day branding work; required for random hardware |
| D8 | Audience | personal / **public** / fleet | ✅ **Public release** | trademark rebrand (F6) is release-blocking; ISO must be GPG-signed |
| D9 | Architecture | amd64 / +arm64 | ✅ **amd64 only** for v1 | halves test matrix |
| D10 | Version scheme | `1.0` / date-based | ✅ **`1.0` + codename** | `calicOS 1.0 "Aegean"` |

**Two combinations in these decisions are load-bearing — do not let them drift:**

1. **D5 + D6 + D8.** Public release + working Secure Boot means you are pinned to
   Debian's *signed* kernel and shim. Any later "let's trim the kernel" idea
   silently breaks the release.
2. **D2 + D3 + D4.** Because updates come from an overlay repo, the GNOME
   configuration must be a *package* (`calicos-defaults`), not a set of
   post-install edits. That is what makes D3 survivable at all.

---

## 8. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| No Wi-Fi on real hardware | High | High | F5 — include `non-free-firmware` from day 1 |
| Cannot rebuild v1.1 | High | High | F1/F2 — declarative config, packages in git |
| Users never get security patches | Medium | Critical | F3 — own apt repo + Debian sources |
| Secure Boot refusal | Medium | High | F4/D6 — stay on signed kernel |
| Trademark complaint | Low | Medium | F6 — full rebrand in `calicos-branding` |
| Installer fails on NVMe/RAID | Medium | Medium | F11 — test matrix includes install-to-disk |
| Build host contaminated | Medium | Low | F7 — build in container, pin snapshot |

---

## 9. Addendum — GNOME 48 consequences (D3 locked)

GNOME was chosen over Plasma. That is defensible — it is Debian's flagship
desktop and the best-tested path in trixie — but it changes the branding work
enough that doc 04 must be written differently. Recording it now.

### 9.1 What you get for free

- `task-gnome-desktop` is the most-tested desktop target in Debian; fewer
  build surprises than any other DE.
- Wayland is default and correct out of the box. No compositor tuning.
- GDM is already visually consistent with the shell — no separate greeter theme
  to maintain.

### 9.2 What gets harder

| Surface | Plasma approach | GNOME approach | Friction |
|---|---|---|---|
| Shell chrome (top bar, overview) | Global Theme `.tar.gz` | Not themeable without the User Themes extension + per-release CSS patches | **High** |
| App theming | Qt + Kvantum + GTK | libadwaita ignores GTK themes; only light/dark + accent colour apply | **High** |
| Login screen | SDDM theme package | GDM: `/etc/gdm3/greeter.dconf-defaults` + shell theme | Medium |
| Icons | any | any (still fully supported) | Low |
| Wallpaper | any | any (`picture-uri` + `picture-uri-dark`) | Low |

### 9.3 The branding playbook that actually works on GNOME

1. **Accent colour is your primary lever.** `org.gnome.desktop.interface
   accent-color` (GNOME 47+) is honoured by *both* libadwaita apps and the
   shell. One dconf default and ~80% of the UI adopts calicOS's identity. This
   is the single highest-leverage branding decision in the project.
2. **Wallpaper pair** — light + dark variants, bound to `picture-uri` and
   `picture-uri-dark`.
3. **Icon theme** — Papirus-Dark or a custom set. It is the one visual layer
   that always applies, including to libadwaita apps.
4. **Fonts** — `font-name`, `document-font-name`, `monospace-font-name`. Cheap,
   highly visible, zero breakage risk.
5. **GDM** — greeter background + logo. This is the first screen a user sees;
   it is worth disproportionate effort.
6. **Do not ship a patched `gnome-shell.css`.** It breaks on every point release
   and is the #1 cause of "my respin looks broken after `apt upgrade`." If a
   brand element requires patching shell CSS, drop the element instead.

Everything desktop-independent — Plymouth splash, GRUB theme, Calamares
branding, `/etc/os-release` — is unchanged from §4.

Deliverable for doc 04: `calicos-defaults` carrying
`/etc/dconf/db/local.d/00-calicos` (with `dconf update` in `postinst`) and
`/etc/gdm3/greeter.dconf-defaults`.

### 9.4 Release-blocking items, now that D8 = public

- **Trademark rebrand (F6) is no longer cosmetic** — it is a precondition for
  publishing, not a polish task.
- **Secure Boot must work on unknown hardware** → D5/D6 stand. No custom kernel.
- **ISO must be GPG-signed** with a published key, alongside SHA256, plus a
  download page that lists both.
- **You need a public issue tracker** and a documented bug-report procedure.
  Shipping to strangers means bugs from hardware you have never seen.

---

## 10. What Step 2 will be

All decisions are settled, so the next document is **`01-build-environment.md`**:
the host/VM spec, the `debian:trixie` container, the pinned `snapshot.debian.org`
date, and a verified `lb config` invocation for **trixie + GNOME 48 +
`non-free-firmware`** — i.e. the point where one command yields a bootable,
*unbranded* calicOS ISO that reaches a GNOME login prompt in QEMU.

That ISO is the project's first real milestone. Branding (doc 04) comes after it
boots, never before — otherwise you cannot tell a theming bug from a build bug.
