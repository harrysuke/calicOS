# calicOS — Linux desktop trends and adoptable opportunities

Research date: 2026-12-04. Scope: signals from 2025-10 to 2026-11, mapped to the
locked architecture in `docs/00-architecture-review.md` (decisions D1–D10) and
the current package definition in `packages/calicos-meta/debian/control`.

## 1. Executive summary

The 2025–2026 Linux desktop uptick is real but smaller than the headlines. The
durable drivers are **Windows 10 end-of-support (2025-10-14) plus TPM 2.0
hardware exclusion**, **gaming becoming a genuine entry point**, and **European
public-sector digital sovereignty with actual budgets**. The architectural
shift is toward **immutable/atomic systems with rollback**, and **Flathub has
won the app-format war**.

For calicOS the highest-value moves are *not* a new base or a new package
manager. They are thin layers on top of what already exists:

| Priority | Opportunity | Fit with locked decisions | Effort |
|---|---|---|---|
| P0 | Windows-switcher onboarding in `calicos-welcome` | Full (D3/D4 unchanged) | Low |
| P0 | Flathub as a first-class, documented app source | Full (D4 unchanged) | Low |
| P1 | "Rollback-lite": opt-in Btrfs snapshots + known-good kernel boot | Full (D4/D5 unchanged) | Medium |
| P1 | Optional gaming meta package, not a gaming fork | Full (meta-package model) | Medium |
| P1 | Procurement-grade provenance (SBOM, signed manifest, patch policy) | Full (reinforces D2/D4) | Medium |
| P2 | Lite/XFCE edition for 4 GB-era hardware | New edition after 1.0 | Medium |
| P3 | Local-AI / ARM / RISC-V editions | Watch only | High / uncertain |

Explicitly **do not** chase: full immutability (violates D4 and "customisation
is a package"), Snap as default, kernel-level anti-cheat support, native
Microsoft Office/Adobe support, or single-month StatCounter spikes.

---

## 2. Market signals (with the caveats attached)

Share figures measure different things; quote them with their source.

| Source | What it measures | Reading |
|---|---|---|
| Cloudflare Radar, bot-filtered | Human desktop HTTP requests | Linux 2.89% (Aug–Oct 2024) → 3.22% (2025) → **4.45% (2026)** |
| Cloudflare Radar, Linux+ChromeOS | Same, parser family combined | 5.11% → 5.28% → **5.88%** — about half of Linux's apparent gain is ChromeOS UA reclassification |
| StatCounter, worldwide desktop | Page-view UA share | **5.66%** in 2026-10 (3.33% in 2025-10) |
| StatCounter, US desktop | Page-view UA share | 6.33 / 11.87 / 17.78 / 3.69 / 5.57 % for Jun–Oct 2026 — **unusable as a trend**; an installed base cannot triple and collapse in two months |
| Valve Steam Hardware Survey | Sampled Steam clients | Linux **3.95%** (2026-10), peak 5.33% (2026-03); among Linux gamers CachyOS **16.3%** > SteamOS 13.89%; AMD CPUs ~66–70% |
| Regional (StatCounter 2026-10) | Desktop page views | India 12.26%, Germany 6.64%, US 5.57%, Europe 4.96%, **China 1.96%** |

**Conclusion:** the honest operating number is **4–6% of human desktop traffic,
flat-to-modestly-growing once ChromeOS is accounted for**. Growth is driven by
push factors (Windows), not by Linux suddenly outperforming on UX.

### 2.1 Demand shift: "don't make me buy new hardware"

Win10 free support ended 2025-10-14; Win11 requires TPM 2.0 and a supported
CPU. Zorin OS, positioned at Windows switchers, reported ~100k downloads in two
days and ~2M in three months, roughly three-quarters from Windows users.
Canonical enterprise desktop enquiries reportedly rose ~340%; System76 lead
times stretched past 16 weeks; Dell expanded Linux preloads from 2 to 7 models.

The new user is **price-sensitive, non-technical, and on a still-functional
2016–2019 PC**. Their question is not "how do I customise my desktop" but
"will my printer, bank site, and Word files work tomorrow".

### 2.2 Demand shift: gaming as an entry point

Proton now runs roughly 106k of Steam's ~118k titles; Fortnite entered Linux
beta in 2026-12. Critically, the Steam Linux installed base is
**decentralising** — CachyOS overtook SteamOS, and Bazzite held ~7.8% in August
2026 — meaning users are *choosing* Linux on their own gaming PCs, not just
buying a Deck. AMD CPU dominance (~66%) gives a clear optimisation target.

The remaining hard gap is **kernel-level anti-cheat** in competitive
multiplayer titles; that is a publisher policy problem, not something a distro
can ship around.

### 2.3 Demand shift: sovereignty buyers with budget

| Programme | Scale | Verified status |
|---|---|---|
| Schleswig-Holstein (DE) | ~30,000 workstations | ~80% on LibreOffice by late 2025; 44k+ mailboxes moved 2025-10; ~80% of MS licences cancelled; claimed €15M/yr savings vs €9M 2026 tranche. State chancellery moved 200+ desks in 2026-09; **~20 stayed on Windows for departmental software** |
| GendBuntu (FR) | 103,164 workstations (97%) | 17 years continuous; €2M/yr licence savings (post-2014 scope), ~40% TCO reduction; documented by the European Commission |
| DINUM (FR) | Reported 2.5M workstations | Direction reported 2026-04-08; founding document **not published**; plans due autumn 2026 — a target, not a completed migration |
| Denmark | ~38-person pilot | Paused after reorganisation; not a migration path |

The lesson is consistent: office suite first, OS last, and the project ends
when the **last Access-style departmental application** is retired. The
procurement need is reproducibility, patch compliance, asset inventory and
support SLAs — not a flashier desktop.

### 2.4 Demand shift: "it must not break"

Immutable/atomic distros are the fastest-growing category: Fedora Atomic,
Universal Blue (Bluefin/Aurora/Bazzite), openSUSE Aeon, NixOS, Vanilla OS 2
(Debian-based), and KDE Linux (alpha, Arch-based, Flatpak-only). The driver is
prosaic — **one bad update means a house call** — not aesthetics.

Packaging has settled: **Flathub is the default app store** for GNOME, KDE,
Fedora, Vanilla OS, uBlue, COSMIC and Steam Deck; Snap has retreated to Ubuntu
and derivatives; AppImage stays niche. Ubuntu still has no stable immutable
desktop (Core Desktop rebooted 2026-10, daily images expected in the 27.04
cycle).

### 2.5 Demand shift: old hardware and new architectures

4 GB machines run Mint/Ubuntu far better than Win11 runs on unsupported
silicon, creating a refurbished-PC + lightweight-distro niche. Meanwhile Ubuntu
26.04 LTS added RISC-V and Snapdragon ARM64 images and raised its *recommended*
RAM to 6 GB; Fedora Asahi Remix is the supported Linux for Apple Silicon.
D9 locks calicOS to amd64 for 1.0 — treat ARM/RISC-V as a later decision, not
a current opportunity.

---

## 3. Adoptable opportunities for calicOS

### P0 — Windows-switcher onboarding (low effort, full architecture fit)

`calicos-welcome` already runs on first boot. Extend it — still as a package —
with an opt-in "Coming from Windows?" flow:

- one-click GNOME layout presets (bottom dock + Minimise/Maximise buttons) via
  dconf, shipped in `calicos-defaults`;
- a plain-language guide to NTFS partition mounting, printer setup, and
  fingerprint/Wi-Fi caveats (the hardware items that generate real support
  calls);
- a file-format check for LibreOffice (`.docx`/`.xlsx`/macro-bearing files)
  that links to a local compatibility checklist;
- an explicit "what we do not do" section: no kernel anti-cheat, no native
  Photoshop/Office — honesty converts better than overclaiming.

Why now: this is the cohort Zorin proved exists, and it costs one package
change, not an architecture change.

### P0 — Flathub as a first-class app source (low effort)

`calicos-meta` already installs `flatpak` and
`gnome-software-plugin-flatpak`, but no Flathub remote is configured anywhere
in the repo. Add the Flathub remote in `calicos-defaults` (idempotent postinst
or dconf-adjacent hook), document the third-party-repo policy, and verify that
GNOME Software shows Flathub apps in the ISO acceptance test. Keep Debian apt
as the system source; Flathub is for apps only. This aligns with D4 while
capturing the one packaging decision the market has actually settled.

### P1 — Rollback-lite, not immutability (medium effort)

Full ostree-style immutability would break D4 and the "customisation is a
package" rule. Capture the *user benefit* instead:

- offer Btrfs as an opt-in Calamares root filesystem choice;
- ship a `calicos-rescue` package with snapshot helper scripts and GRUB entries
  for the previous known-good kernel (Debian already keeps prior kernels);
- document recovery in `docs/` and test it in the QEMU matrix.

This delivers "a bad update is reversible" without changing how calicOS is
built or updated.

### P1 — Optional gaming meta package (medium effort)

Do not fork. Add `calicos-meta-gaming` alongside `calicos-meta`, installable on
top of a normal system: Steam, Gamemode, MangoHud, `mesa-utils`, Flatpak
Proton-GE tooling, and AMD-oriented defaults. Keep the signed Debian kernel
(D5/D6) — that means newest-GPU enablement may lag, so qualify hardware in the
release notes rather than promising parity with CachyOS. The anti-cheat gap
must stay documented as a limitation.

### P1 — Procurement-grade provenance (medium effort)

calicOS already pins builds to `snapshot.debian.org` timestamps, which is a
genuine differentiator for sovereign/public-sector buyers. Make it auditable:

- publish an SBOM and a signed checksum manifest beside each ISO;
- document the `calicos` overlay repo's key rotation and patch SLA;
- state the update policy in one page (security updates, point releases,
  hardware support lifetime);
- position honestly: calicOS can replace the OS layer, but the "last 10%" of
  departmental Windows applications is an integrator/partner problem.

### P2 — Lite edition (after 1.0)

A repo-derived XFCE or LXQt edition reusing the same branding packages and
`calicos-*` overlay would address the 4 GB / refurbished-PC segment. D3 locks
GNOME for 1.0; keep this as a clearly separate edition so the flagship is not
diluted. Validate demand before investing — the segment is real but served by
Mint XFCE and antiX already.

### P3 — Watchlist: local AI, ARM/RISC-V

Local-LLM interest is visible (Ollama tutorials, offline/private inference) and
fits the sovereignty narrative, but there is no distro-level demand signal yet
— treat as a position paper, not a shipping edition. ARM/RISC-V has real
momentum (Ubuntu 26.04, Asahi) but conflicts with D9 and would double the
build/verification matrix.

---

## 4. What not to adopt, and why

| Temptation | Reason to decline |
|---|---|
| Switch base to an immutable/ostree design | Violates D4 and "branding is packages"; users lose apt overlay upgrade path |
| Default to Snap | Flathub has won; Snap would fight GNOME Software and the ecosystem |
| Promise anti-cheat gaming support | Publisher policy, outside distro control |
| Bundle Wine/Office clone as "Office replacement" | Format/macro fidelity is the actual blocker; overpromising damages trust |
| Rebrand around double-digit StatCounter share | Data restated; bot/ChromeOS artefacts — credibility risk |
| Multi-arch in 1.0 | D9 amd64-only; build and test cost doubles before first ISO is verified |

---

## 5. Recommended sequence

1. **Before 1.0 ships:** Flathub remote + Windows-switcher onboarding + a
   one-page security/update policy. All three fit inside existing packages.
2. **1.0 → 1.1:** rollback-lite (Btrfs opt-in + known-good boot), gaming meta
   package, signed manifest/SBOM in the release workflow.
3. **After 1.1, gated on evidence:** Lite edition; reassess ARM once the amd64
   ISO boots and the QEMU matrix is green.
4. **Continuous:** track Cloudflare Radar (bot-filtered) and Steam Survey
   quarterly, not StatCounter month-to-month; revisit the Windows-migration
   cohort after Win10 ESU ends 2027-10-12.

**Open risk in the data:** ~half of Linux's measured 2026 gain may be ChromeOS
UA reclassification rather than people switching. That argues for the P0
onboarding work (cheap, directly targets real switchers) over expensive
platform bets.

## Sources

- Cloudflare Radar OS share analysis (bot-filtered, pulled 2026-11-03): https://technologychecker.io/blog/linux-market-share
- StatCounter Oct 2026 desktop share summary: https://foro3d.com/en/2026/noviembre/windows-11-alcanza-el-742-por-ciento-del-escritorio-en-octubre-de-2026.html
- Steam Linux 3.95% / CachyOS leads: https://fosswire.org/news/steam-on-linux-reaches-395-in-october-2026-survey-cachyos-le
- Win10 EOL and switcher motivations: https://www.techrescueonline.co.uk/?p=5800
- Schleswig-Holstein chancellery migration and the 20-machine tail: https://www.yeandel.co.uk/22-q3-2026-updates/schleswig-holstein-linux-desktop.html
- European government open-source programmes compared: https://www.comparethecloud.net/articles/european-government-open-source-programmes-compared
- Immutable distros and Flathub's 2026 verdict: https://labhub.hopto.org/blog/culture/2026-05-15-linux-desktop-2026-cosmic-gnome-47-kde-plasma-6-wayland-asahi-nixos-deep-dive?lang=en
- French DINUM directive and sovereignty context: https://ozeye.ai/blog/eu-ditching-microsoft-ai-sovereignty
