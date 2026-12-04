# Build container for calicOS.
#
# The image is built inside debian:trixie on purpose (finding F7): the host OS
# must never contribute a package, a library version or a config file to the
# image. What is in this file plus ci/build.sh is the entire build environment.
#
#   docker build -t calicos-build ci/
#   docker run --rm -v "$PWD":/build -w /build calicos-build ci/build.sh
#
# Note: --privileged is not required, but the container does need to be able to
# mount and chroot, so run it with the default Docker capabilities on a Linux
# host (or Docker Desktop with the Linux engine).

FROM debian:trixie

ENV DEBIAN_FRONTEND=noninteractive \
    LC_ALL=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
        live-build \
        debootstrap \
        debhelper \
        dpkg-dev \
        build-essential \
        fakeroot \
        xorriso \
        squashfs-tools \
        dosfstools \
        mtools \
        isolinux \
        syslinux-common \
        syslinux-utils \
        grub-common \
        grub-pc-bin \
        grub-efi-amd64-bin \
        gpg \
        gpgv \
        ca-certificates \
        git \
        python3 \
        python3-numpy \
        python3-pil \
        file \
        rsync \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
