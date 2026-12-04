#!/bin/sh
# calicos-firstboot - one-shot adjustment after calicOS has been written to disk.
#
# The live medium and the installed system share one rootfs, so the installer
# launcher is present after installation too. Remove it here rather than at
# install time, so a user who reinstalls from the live session still has it.
set -eu

if grep -q 'boot=live' /proc/cmdline 2>/dev/null; then
	# Still running from the live medium; nothing to do.
	exit 0
fi

rm -f /usr/share/applications/calicos-installer.desktop
rm -f /etc/xdg/autostart/calicos-installer.desktop

# The unit is gated on the file we just removed, so it will not run again.
systemctl disable calicos-firstboot.service >/dev/null 2>&1 || true

exit 0
