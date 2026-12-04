#!/bin/sh
# verify-iso.sh - check that a built ISO is actually calicOS.
#
# The build succeeding proves nothing: the interesting failures are an image
# that boots but still says Debian, one with no Plymouth theme, or one where
# calicos-branding silently failed to install. This script inspects the
# squashfs inside the ISO and asserts the things that matter.
#
#   ci/verify-iso.sh out/calicos-1.0-amd64.iso
#
# Requires xorriso and squashfs-tools.
set -eu

iso=${1:?usage: verify-iso.sh PATH-TO-ISO}
[ -f "$iso" ] || { echo "verify-iso: $iso not found" >&2; exit 1; }

work=$(mktemp -d "${TMPDIR:-/tmp}/calicos-verify.XXXXXX")
trap 'rm -rf "$work"' EXIT INT TERM

fail=0
ok() { printf '  ok    %s\n' "$*"; }
bad() {
	printf '  FAIL  %s\n' "$*"
	fail=1
}

printf 'verifying %s\n' "$iso"

# --- ISO metadata ------------------------------------------------------------

volume=$(xorriso -indev "$iso" -pvd_info 2>/dev/null |
	grep -i '^Volume id' | head -n 1 |
	sed "s/^[^:]*: *//; s/^['\"]//; s/['\"][[:space:]]*$//")
case "$volume" in
CALICOS*) ok "volume id is $volume" ;;
*) bad "volume id is '${volume:-none}', expected CALICOS*" ;;
esac

# --- extract the root filesystem --------------------------------------------

printf '  ..    extracting filesystem.squashfs (this takes a minute)\n'
xorriso -osirrox on -indev "$iso" \
	-extract /live/filesystem.squashfs "$work/fs.squashfs" 2>/dev/null ||
	{ echo "verify-iso: cannot extract /live/filesystem.squashfs" >&2; exit 1; }

# unsquashfs prefixes entries with the default extraction root; normalise so
# both forms of output compare cleanly.
list=$(unsquashfs -l "$work/fs.squashfs" | sed 's|^squashfs-root/*||')

has() { printf '%s\n' "$list" | grep -qx "$1"; }

# Paths on the ISO itself (outside the squashfs) are checked with xorriso.
in_iso() { xorriso -indev "$iso" -ls "$1" >/dev/null 2>&1; }

# --- identity (trademark compliance, finding F6) -----------------------------

os_release=$(unsquashfs -cat "$work/fs.squashfs" usr/lib/os-release 2>/dev/null || true)
case "$os_release" in
*"ID=calicos"*) ok "os-release identifies as calicos" ;;
*) bad "os-release does not contain ID=calicos" ;;
esac
case "$os_release" in
*"ID_LIKE=debian"*) ok "os-release keeps ID_LIKE=debian" ;;
*) bad "os-release is missing ID_LIKE=debian (derivative tooling relies on it)" ;;
esac

if has "usr/share/pixmaps/debian-logo.png"; then
	bad "Debian logo is still present in the image"
else
	ok "no Debian logo in the image"
fi

if unsquashfs -cat "$work/fs.squashfs" etc/issue 2>/dev/null | grep -qi calicos; then
	ok "etc/issue identifies the system as calicOS"
else
	bad "etc/issue does not mention calicOS"
fi

# --- branding actually installed --------------------------------------------

for path in \
	usr/share/backgrounds/calicos/calicos-aegean-dark.png \
	usr/share/plymouth/themes/calicos/calicos.script \
	usr/share/grub/themes/calicos/theme.txt \
	etc/calamares/branding/calicos/branding.desc \
	etc/dconf/db/local.d/00-calicos \
	usr/bin/calicos-welcome \
	usr/bin/calicos-info; do
	if has "$path"; then
		ok "$path"
	else
		bad "$path missing"
	fi
done

# --- the package set --------------------------------------------------------

if has "var/lib/dpkg/status"; then
	status=$(unsquashfs -cat "$work/fs.squashfs" var/lib/dpkg/status 2>/dev/null || true)
	for pkg in calicos-meta calicos-branding calicos-defaults calicos-welcome calicos-archive-keyring calamares; do
		if printf '%s' "$status" | grep -q "^Package: $pkg$"; then
			ok "package $pkg installed"
		else
			bad "package $pkg not installed"
		fi
	done
	for pkg in live-boot live-config; do
		if printf '%s' "$status" | grep -q "^Package: $pkg$"; then
			ok "package $pkg installed"
		else
			bad "package $pkg not installed (the image will not boot live)"
		fi
	done
else
	bad "no dpkg status file in the image"
fi

# --- boot menu --------------------------------------------------------------

xorriso -osirrox on -indev "$iso" -extract /boot/grub/grub.cfg "$work/grub.cfg" 2>/dev/null || true
if [ -f "$work/grub.cfg" ]; then
	if grep -q 'themes/calicos/theme.txt' "$work/grub.cfg"; then
		ok "grub.cfg points at the calicOS theme"
	else
		bad "grub.cfg does not reference the calicOS theme"
	fi
	if grep -q 'Debian GNU/Linux' "$work/grub.cfg"; then
		bad "grub.cfg still shows 'Debian GNU/Linux'"
	else
		ok "grub.cfg has no Debian product name"
	fi
else
	bad "no /boot/grub/grub.cfg in the ISO"
fi

if in_iso boot/grub/x86_64-efi; then
	ok "UEFI bootloader present"
else
	bad "no /boot/grub/x86_64-efi on the ISO (UEFI boot will fail)"
fi

if in_iso isolinux/isolinux.bin; then
	ok "BIOS bootloader present"
else
	bad "no isolinux/isolinux.bin on the ISO (BIOS boot will fail)"
fi

printf '\n'
if [ "$fail" = 0 ]; then
	echo "verify-iso: PASS"
	exit 0
fi
echo "verify-iso: FAIL" >&2
exit 1
