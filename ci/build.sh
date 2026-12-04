#!/bin/sh
# build.sh - build calicOS end to end.
#
# Runs inside ci/Dockerfile's image, or on any Debian 13 host that has the
# packages listed in ci/Dockerfile installed. Requires root (live-build mounts
# and chroots).
#
#   ci/build.sh              # packages + ISO
#   ci/build.sh --debs-only  # packages only, ~30 s, for iterating on branding
#   ci/build.sh --keep       # do not delete out/build afterwards
#
# Environment:
#   CALICOS_VERSION   default 1.0
#   CALICOS_SNAPSHOT  snapshot.debian.org timestamp for a reproducible release
#   CALICOS_GPG_KEY   key id used to sign the ISO (skipped when unset)
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"

version=${CALICOS_VERSION:-1.0}
out="$root/out"
build="$out/build"
debs="$out/debs"
iso="$out/calicos-$version-amd64.iso"

debs_only=0
keep=0
for arg in "$@"; do
	case "$arg" in
	--debs-only) debs_only=1 ;;
	--keep) keep=1 ;;
	-h | --help)
		sed -n '2,18p' "$0"
		exit 0
		;;
	*)
		echo "build.sh: unknown argument: $arg" >&2
		exit 2
		;;
	esac
done

say() { printf '\n==> %s\n' "$*"; }

# --- 0. preconditions --------------------------------------------------------

say "checking the build host"

# Normalise file modes before touching anything else.
#
# A checkout made on Windows (or extracted from a zip) frequently has the
# executable bit set on *every* file. debhelper notices an executable
# debian/*.install and tries to run it as a config program, which fails with
# "Permission denied" halfway through the first package. Git records the right
# modes, but a bind-mounted NTFS tree does not. Set the common mode first, then
# restore the small, explicit set of scripts that must be executable.
for tree in packages config tools ci docs branding; do
	if [ -d "$root/$tree" ]; then
		find "$root/$tree" -type f -exec chmod 0644 {} +
	fi
done
chmod 0644 "$root/Makefile" "$root/README.md" "$root/.gitignore" 2>/dev/null || true

mark_executable() {
	if [ -e "$1" ]; then
		chmod 0755 "$1"
	fi
}
mark_executable "$root/ci/build.sh"
mark_executable "$root/ci/verify-iso.sh"
mark_executable "$root/tools/gen-assets.py"
for f in "$root"/tools/*.sh; do mark_executable "$f"; done
mark_executable "$root/auto/config"
for f in "$root"/config/hooks/live/*.hook.*; do mark_executable "$f"; done
for f in "$root"/packages/*/debian/rules \
	"$root"/packages/*/debian/*.postinst "$root"/packages/*/debian/*.preinst \
	"$root"/packages/*/debian/*.prerm "$root"/packages/*/debian/*.postrm; do
	mark_executable "$f"
done
mark_executable "$root/packages/calicos-branding/rootfs/usr/lib/calicos/install-override"
mark_executable "$root/packages/calicos-branding/rootfs/usr/bin/calicos-installer"
mark_executable "$root/packages/calicos-welcome/rootfs/usr/bin/calicos-welcome"
mark_executable "$root/packages/calicos-welcome/rootfs/usr/bin/calicos-info"
mark_executable "$root/packages/calicos-welcome/rootfs/usr/lib/calicos/firstboot.sh"
if [ "$(id -u)" != 0 ] && [ "$debs_only" = 0 ]; then
	echo "build.sh: live-build must run as root (use sudo or the container)" >&2
	exit 1
fi
if [ "$debs_only" = 0 ]; then
	for tool in lb xorriso mksquashfs dpkg-buildpackage; do
		command -v "$tool" >/dev/null 2>&1 || {
			echo "build.sh: missing $tool - see ci/Dockerfile" >&2
			exit 1
		}
	done
	# live-build insists on a writable, non-network build directory.
	avail=$(df -Pk "$root" | awk 'NR==2 {print int($4 / 1048576)}')
	if [ "$avail" -lt 15 ]; then
		echo "build.sh: ${avail} GiB free, need at least 15 GiB (finding F9)" >&2
		exit 1
	fi
fi

mkdir -p "$out" "$debs"

# --- 1. artwork --------------------------------------------------------------

say "generating branding assets"
if [ -f tools/gen-assets.py ]; then
	python3 tools/gen-assets.py
else
	echo "build.sh: tools/gen-assets.py is missing" >&2
	exit 1
fi

# --- 2. packages -------------------------------------------------------------

say "staging branding into the package tree"
sh tools/stage-branding.sh --package calicos-branding

say "building calicos-* packages"
rm -f "$root"/packages/*.deb
for pkg in "$root"/packages/*/; do
	name=$(basename "$pkg")
	[ -f "$pkg/debian/control" ] || continue
	echo "   $name"
	# debian/rules and maintainer scripts must be executable; a checkout on a
	# filesystem without the mode bit (or a zip download) loses that.
	chmod +x "$pkg/debian/rules"
	for script in "$pkg"/debian/*.postinst "$pkg"/debian/*.preinst \
		"$pkg"/debian/*.prerm "$pkg"/debian/*.postrm; do
		if [ -e "$script" ]; then
			chmod +x "$script"
		fi
	done
	(cd "$pkg" && dpkg-buildpackage -b -us -uc -d >"$out/build-$name.log" 2>&1) || {
		echo "build.sh: $name failed, see $out/build-$name.log" >&2
		tail -n 30 "$out/build-$name.log" >&2
		exit 1
	}
done

mv "$root"/packages/*.deb "$debs"/ 2>/dev/null || true
ls -l "$debs"
if [ "$(ls "$debs"/*.deb 2>/dev/null | wc -l)" -lt 5 ]; then
	echo "build.sh: expected 5 calicos packages, got fewer" >&2
	exit 1
fi

if [ "$debs_only" = 1 ]; then
	say "packages built in $debs"
	exit 0
fi

# --- 3. live-build tree ------------------------------------------------------

say "preparing the live-build tree"
rm -rf "$build"
mkdir -p "$build"
cp -a "$root/config" "$build/config"
# Git does not track empty directories, and *.deb inside is gitignored, so the
# destination has to be created explicitly.
mkdir -p "$build/config/packages.chroot" "$build/auto"
cp "$root/auto/config" "$build/auto/config"
chmod +x "$build/auto/config"
for hook in "$build"/config/hooks/live/*.hook.*; do
	if [ -e "$hook" ]; then
		chmod +x "$hook"
	fi
done

cp "$debs"/*.deb "$build/config/packages.chroot/"

# Build provenance, shown by calicos-info and the welcome window.
mkdir -p "$build/config/includes.chroot/etc/calicos"
{
	echo "VERSION=$version"
	echo "CODENAME=${CALICOS_CODENAME:-Aegean}"
	echo "BUILD_ID=$(date -u +%Y%m%d-%H%M%S)"
	echo "BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
	echo "GIT_COMMIT=$(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo unknown)"
	echo "SNAPSHOT=${CALICOS_SNAPSHOT:-none}"
} >"$build/config/includes.chroot/etc/calicos/build-info"

# --- 4. build ----------------------------------------------------------------

say "lb config"
(cd "$build" && lb config)

say "lb build (this takes 20-40 minutes)"
(cd "$build" && lb build)

# --- 5. artifacts ------------------------------------------------------------

say "collecting artifacts"
# live-build's output name has changed across versions ("live-image-amd64.hybrid.iso",
# "calicos-amd64.hybrid.iso", and versioned variants), so do not guess it.
image=$(find "$build" -maxdepth 1 -type f -name '*.iso' | head -n 1 || true)
if [ -z "$image" ] || [ ! -f "$image" ]; then
	echo "build.sh: no ISO produced - check $build for logs" >&2
	exit 1
fi
mv "$image" "$iso"

# Package manifest: the other half of "what is in this build". Read straight
# from the chroot's dpkg database, which needs no chroot privileges.
if [ -d "$build/chroot/var/lib/dpkg" ]; then
	dpkg-query --admindir="$build/chroot/var/lib/dpkg" -W \
		-f='${Package}\t${Version}\n' >"$out/calicos-$version-manifest.txt" 2>/dev/null || true
fi

(cd "$out" && sha256sum "$(basename "$iso")" >"$(basename "$iso").sha256")

if [ -n "${CALICOS_GPG_KEY:-}" ]; then
	say "signing the ISO"
	gpg --batch --yes --local-user "$CALICOS_GPG_KEY" \
		--detach-sign --armor --output "$iso.asc" "$iso"
fi

if [ "$keep" = 0 ]; then
	rm -rf "$build/chroot" "$build/binary" "$build/bootstrap" "$build/cache"
fi

say "done"
ls -lh "$iso" "$out"/*.sha256
printf '\nBoot it with:  make vm   (or make vm-uefi)\n'
