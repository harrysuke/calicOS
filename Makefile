# calicOS - build entry points.
#
# Everything here runs on Linux (or in the container). On Windows, use a Linux
# VM or the GitHub Actions workflow; see docs/01-build-environment.md.
#
#   make debs     build the five calicos-* packages        (~1 min)
#   make iso      build the bootable image                 (~40 min)
#   make check    static checks, no root needed
#   make vm       boot the ISO in QEMU with UEFI
#
# The ISO is a build artifact. Never edit it by hand (finding F12).

SHELL := /bin/sh
VERSION := 1.0
ISO := out/calicos-$(VERSION)-amd64.iso
OVMF := /usr/share/OVMF/OVMF_CODE_4M.fd

.DEFAULT_GOAL := help
.PHONY: help assets debs iso check verify vm vm-uefi vm-bios repo-key sign-iso clean distclean

help:
	@sed -n '2,14p' Makefile | sed 's/^# \{0,1\}//'

assets:
	python3 tools/gen-assets.py

debs:
	sh ci/build.sh --debs-only

iso:
	sh ci/build.sh

check:
	sh tools/check.sh

verify:
	sh ci/verify-iso.sh $(ISO)

# --- test in a VM -----------------------------------------------------------
# UEFI is the interesting case: it is the path most respins break, because the
# Secure Boot chain and the EFI fallback loader are easy to get wrong.
vm: vm-uefi

vm-uefi: $(ISO)
	qemu-system-x86_64 \
		-machine q35 -m 4096 -smp 4 -enable-kvm -cpu host \
		-drive if=pflash,format=raw,readonly=on,file=$(OVMF) \
		-drive file=$(ISO),media=cdrom,readonly=on \
		-boot order=d -vga virtio -display gtk

vm-bios: $(ISO)
	qemu-system-x86_64 \
		-machine q35 -m 4096 -smp 4 -enable-kvm -cpu host \
		-drive file=$(ISO),media=cdrom,readonly=on \
		-boot order=d -vga std -display gtk

# --- release plumbing -------------------------------------------------------

# One-time: create the archive signing key. Commit the exported keyring; the
# private key never leaves your machine or the release runner.
repo-key:
	@mkdir -p branding/keys
	gpg --batch --passphrase '' --quick-gen-key \
		"calicOS Archive <archive@calicos.example>" rsa4096 sign never
	gpg --export --armor "calicOS Archive" > branding/keys/calicos-archive-keyring.gpg
	@echo "wrote branding/keys/calicos-archive-keyring.gpg"

sign-iso: $(ISO)
	gpg --batch --yes --armor --detach-sign \
		--output $(ISO).asc $(ISO)
	cd out && sha256sum calicos-$(VERSION)-amd64.iso > calicos-$(VERSION)-amd64.iso.sha256

# --- cleanup ----------------------------------------------------------------

clean:
	rm -rf out
	sh tools/stage-branding.sh --package calicos-branding --clean

distclean: clean
	rm -rf branding/wallpaper branding/icons branding/plymouth branding/grub \
		branding/gdm branding/calamares branding/logo/*.png
