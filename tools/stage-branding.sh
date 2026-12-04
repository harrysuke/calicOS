#!/bin/sh
# stage-branding.sh - copy generated artwork into the calicos-branding tree.
#
# branding/ is the design source; the package needs the files at their final
# FHS paths. Rather than commit the same PNG twice, the .deb is assembled from
# a staged copy at build time. Called by packages/calicos-branding/debian/rules
# so a bare `dpkg-buildpackage` works too.
#
#   sh tools/stage-branding.sh --package calicos-branding
#   sh tools/stage-branding.sh --package calicos-branding --clean
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
brand="$root/branding"
pkg=""
clean=0

while [ $# -gt 0 ]; do
	case "$1" in
	--package)
		pkg=$2
		shift 2
		;;
	--clean)
		clean=1
		shift
		;;
	-h | --help)
		sed -n '2,12p' "$0"
		exit 0
		;;
	*)
		echo "stage-branding: unknown argument: $1" >&2
		exit 2
		;;
	esac
done

if [ "$pkg" != "calicos-branding" ]; then
	echo "stage-branding: only calicos-branding has generated assets (got '${pkg}')" >&2
	exit 2
fi

dst="$root/packages/calicos-branding/rootfs"
plymouth="$dst/usr/share/plymouth/themes/calicos"
grub="$dst/usr/share/grub/themes/calicos"
calamares="$dst/etc/calamares/branding/calicos"
# The ISO's own GRUB menu needs the theme too, and the binary stage cannot read
# the chroot, so it is staged into the binary includes tree as well.
iso_grub="$root/config/includes.binary/boot/grub/themes/calicos"

if [ "$clean" = 1 ]; then
	rm -rf "$dst/usr/share/backgrounds/calicos" "$dst/usr/share/icons/hicolor" \
		"$dst/usr/share/calicos/branding/svg"
	rm -f "$dst"/usr/share/pixmaps/*.png 2>/dev/null || true
	rm -f "$plymouth"/bg.png "$plymouth"/water.png "$plymouth"/logo.png 2>/dev/null || true
	rm -f "$grub"/*.png 2>/dev/null || true
	rm -f "$calamares"/*.png 2>/dev/null || true
	rm -rf "$root/config/includes.binary/boot"
	exit 0
fi

if [ ! -d "$brand" ]; then
	echo "stage-branding: $brand is missing - run tools/gen-assets.py first" >&2
	exit 1
fi

stage() {
	src=$1
	out=$2
	if [ ! -f "$src" ]; then
		echo "stage-branding: missing asset $src (run tools/gen-assets.py)" >&2
		exit 1
	fi
	mkdir -p "$(dirname "$out")"
	cp -f "$src" "$out"
}

# wallpapers -> /usr/share/backgrounds/calicos
stage "$brand/wallpaper/calicos-aegean-light.png" "$dst/usr/share/backgrounds/calicos/calicos-aegean-light.png"
stage "$brand/wallpaper/calicos-aegean-dark.png" "$dst/usr/share/backgrounds/calicos/calicos-aegean-dark.png"

# GDM background lives with the wallpapers, the logo next to the app icon
stage "$brand/gdm/calicos-gdm-background.png" "$dst/usr/share/backgrounds/calicos/calicos-gdm-background.png"
stage "$brand/gdm/calicos-gdm-logo.png" "$dst/usr/share/pixmaps/calicos-gdm-logo.png"

# app icon + scalable source
stage "$brand/logo/calicos-logo.png" "$dst/usr/share/pixmaps/calicos-logo.png"
stage "$brand/logo/calicos-logo.svg" "$dst/usr/share/calicos/branding/calicos-logo.svg"
for px in 16 24 32 48 64 128 256; do
	stage "$brand/icons/calicos-$px.png" "$dst/usr/share/icons/hicolor/${px}x${px}/apps/calicos-logo.png"
done

# plymouth: theme file names are fixed by calicos.script
stage "$brand/plymouth/calicos-bg.png" "$plymouth/bg.png"
stage "$brand/plymouth/calicos-water.png" "$plymouth/water.png"
stage "$brand/plymouth/calicos-logo.png" "$plymouth/logo.png"

# grub
stage "$brand/grub/background.png" "$grub/background.png"
for f in "$brand"/grub/select_*.png; do
	stage "$f" "$grub/$(basename "$f")"
done

# the same theme, for the ISO's own boot menu
stage "$brand/grub/background.png" "$iso_grub/background.png"
cp -f "$root/packages/calicos-branding/rootfs/usr/share/grub/themes/calicos/theme.txt" "$iso_grub/theme.txt"
for f in "$brand"/grub/select_*.png; do
	stage "$f" "$iso_grub/$(basename "$f")"
done

# calamares
stage "$brand/calamares/productLogo.png" "$calamares/productLogo.png"
stage "$brand/calamares/productIcon.png" "$calamares/productIcon.png"
stage "$brand/calamares/watermark.png" "$calamares/watermark.png"
stage "$brand/calamares/welcome.png" "$calamares/welcome.png"

echo "stage-branding: staged assets into packages/calicos-branding/rootfs"
