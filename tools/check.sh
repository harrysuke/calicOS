#!/bin/sh
# check.sh - static checks that catch the failures which cost build cycles.
#
# Nothing here needs root, a Debian host or network access, so it is safe to
# run on every commit and on any OS with a POSIX shell.
#
#   sh tools/check.sh
set -u

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"

fail=0
errors=0

ok() { printf '  ok    %s\n' "$*"; }
bad() {
	printf '  FAIL  %s\n' "$*"
	fail=$((fail + 1))
}
section() { printf '\n%s\n' "$*"; }

# --- 1. line endings ---------------------------------------------------------
# Written on Windows, built on Linux: a CRLF in a shebang line makes every
# maintainer script fail with "bad interpreter" at install time.
section "line endings"
crlf=$(find . -type f \
	\( -name '*.sh' -o -name '*.hook.*' -o -name 'rules' -o -name 'postinst' \
	-o -name 'prerm' -o -name 'postrm' -o -name 'preinst' \
	-o -name '*.postinst' -o -name '*.prerm' -o -name '*.postrm' -o -name '*.preinst' -o -name 'config' \
	-o -name '*.py' -o -name 'calicos-*' -o -name '*.install' -o -name '*.control' \) \
	-not -path './.git/*' -not -path './out/*' -not -name '*.png' \
	-exec sh -c 'grep -lIq "$(printf "\r")" "$1" 2>/dev/null' _ {} \; -print 2>/dev/null)
if [ -n "$crlf" ]; then
	for f in $crlf; do bad "CRLF line endings: $f"; done
else
	ok "no CRLF line endings in scripts"
fi

# --- 2. packaging ------------------------------------------------------------
section "packaging"
for pkg in packages/*/; do
	name=$(basename "$pkg")
	[ -d "$pkg" ] || continue
	for f in debian/control debian/changelog debian/rules debian/copyright debian/source/format; do
		if [ -f "$pkg/$f" ]; then
			ok "$name/$f"
		else
			bad "$name/$f missing"
		fi
	done

	if [ -f "$pkg/debian/control" ]; then
		for field in Source Package Architecture Description; do
			if grep -q "^$field:" "$pkg/debian/control"; then :; else
				bad "$name/debian/control has no $field field"
			fi
		done
		# Every continuation line in a Depends block must be indented, or
		# dpkg-parsechangelog rejects the file with a confusing error.
		if awk '/^Depends:/{d=1;next} /^[A-Z][A-Za-z-]*:/{d=0} d && NF && $0 !~ /^ /{exit 1}' \
			"$pkg/debian/control"; then :; else
			bad "$name/debian/control has an unindented Depends continuation"
		fi
	fi

	# install manifests must point at files that exist (globs allowed:
	# dh_install expands src/*, so a literal -e test would reject it).
	install_source_exists() {
		for candidate in $1; do
			if [ -e "$candidate" ]; then
				return 0
			fi
		done
		return 1
	}
	for inst in "$pkg"/debian/*.install; do
		[ -f "$inst" ] || continue
		while read -r src _dest; do
			case "$src" in '' | '#'*) continue ;; esac
			if ! install_source_exists "$pkg/$src"; then
				bad "$(basename "$inst"): source '$src' does not exist"
			fi
		done <"$inst"
	done
done

# --- 3. shell syntax --------------------------------------------------------
section "shell syntax"
count=0
for f in $(find . -type f \
	\( -name '*.sh' -o -name '*.hook.*' -o -name 'postinst' -o -name 'prerm' \
	-o -name 'postrm' -o -name 'preinst' \
	-o -name '*.postinst' -o -name '*.prerm' -o -name '*.postrm' -o -name '*.preinst' -o -name 'config' \) \
	-not -path './.git/*' -not -path './out/*'); do
	head -n 1 "$f" | grep -q '^#!.*sh' || continue
	if sh -n "$f" 2>/dev/null; then
		count=$((count + 1))
	else
		bad "syntax error: $f"
		sh -n "$f" 2>&1 | head -n 3
	fi
done
ok "$count shell scripts parse"

# main scripts without a .sh extension
for f in packages/calicos-branding/rootfs/usr/lib/calicos/install-override \
	packages/calicos-branding/rootfs/usr/bin/calicos-installer \
	packages/calicos-welcome/rootfs/usr/bin/calicos-info \
	packages/calicos-welcome/rootfs/usr/lib/calicos/firstboot.sh; do
	if [ -f "$f" ]; then
		sh -n "$f" 2>/dev/null || bad "syntax error: $f"
	fi
done

# --- 4. executable bits -----------------------------------------------------
section "executable bits"
for f in auto/config config/hooks/live/*.hook.* \
	packages/*/debian/rules packages/*/debian/postinst packages/*/debian/prerm \
	tools/*.sh ci/*.sh \
	packages/calicos-branding/rootfs/usr/lib/calicos/install-override \
	packages/calicos-branding/rootfs/usr/bin/calicos-installer \
	packages/calicos-welcome/rootfs/usr/bin/calicos-welcome \
	packages/calicos-welcome/rootfs/usr/bin/calicos-info \
	packages/calicos-welcome/rootfs/usr/lib/calicos/firstboot.sh; do
	[ -e "$f" ] || continue
	if [ -x "$f" ]; then :; else
		bad "not executable: $f"
	fi
done
ok "checked executable bits"

# --- 5. python ---------------------------------------------------------------
section "python"
if command -v python3 >/dev/null 2>&1; then
	for f in tools/gen-assets.py packages/calicos-welcome/rootfs/usr/bin/calicos-welcome; do
		if python3 -m py_compile "$f" 2>/dev/null; then
			ok "$f compiles"
		else
			bad "$f does not compile"
			python3 -m py_compile "$f" 2>&1 | head -n 3
		fi
	done
	find . -name '__pycache__' -type d -not -path './.git/*' -exec rm -rf {} + 2>/dev/null || true
else
	printf '  skip  python3 not available\n'
fi

# --- 6. branding assets ------------------------------------------------------
section "branding assets"
for f in \
	branding/wallpaper/calicos-aegean-light.png \
	branding/wallpaper/calicos-aegean-dark.png \
	branding/logo/calicos-logo.png \
	branding/logo/calicos-logo.svg \
	branding/plymouth/calicos-bg.png \
	branding/plymouth/calicos-water.png \
	branding/plymouth/calicos-logo.png \
	branding/grub/background.png \
	branding/grub/select_c.png \
	branding/gdm/calicos-gdm-background.png \
	branding/calamares/productLogo.png; do
	if [ -f "$f" ]; then :; else
		bad "$f missing (run: python3 tools/gen-assets.py)"
	fi
done
ok "branding asset set present"

# plymouth script must reference images that ship next to it
script=packages/calicos-branding/rootfs/usr/share/plymouth/themes/calicos/calicos.script
if [ -f "$script" ]; then
	for img in $(sed -n 's/.*Image ("\([a-z]*\.png\)").*/\1/p' "$script" | sort -u); do
		if [ -f "branding/plymouth/calicos-${img%%-*}.png" ] || [ -f "branding/plymouth/calicos-${img}" ]; then :; else
			bad "plymouth theme references $img with no matching asset"
		fi
	done
	ok "plymouth theme image references resolve"
fi

# --- 7. dconf ---------------------------------------------------------------
section "dconf defaults"
dconf=packages/calicos-defaults/rootfs/etc/dconf/db/local.d/00-calicos
if [ -f "$dconf" ]; then
	bad_keys=$(awk '
		/^\[.*\]$/ { next }
		/^[[:space:]]*($|#)/ { next }
		/^[a-z0-9-]+=/ { next }
		{ print NR": "$0 }
	' "$dconf")
	if [ -n "$bad_keys" ]; then
		printf '%s\n' "$bad_keys" | while read -r line; do bad "unparseable dconf line $line"; done
	else
		ok "dconf keys are well formed"
	fi
	if grep -q "picture-uri-dark" "$dconf"; then
		ok "wallpaper pair defined"
	else
		bad "picture-uri-dark missing: the dark scheme will fall back to a solid colour"
	fi
else
	bad "dconf defaults file missing"
fi

# --- 8. package list --------------------------------------------------------
section "package list"
list=config/package-lists/calicos.list.chroot
if [ -f "$list" ]; then
	for pkg in calicos-meta calicos-branding calicos-defaults calicos-welcome calicos-archive-keyring calamares; do
		if grep -qx "$pkg" "$list"; then :; else
			bad "$pkg not in the package list"
		fi
	done
	ok "package list covers the calicos packages"
fi

# --- summary ----------------------------------------------------------------
printf '\n'
if [ "$fail" -eq 0 ]; then
	echo "check: PASS"
	exit 0
fi
echo "check: FAIL ($fail problem(s))" >&2
exit 1
