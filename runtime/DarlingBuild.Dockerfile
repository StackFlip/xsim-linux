# Builder image for compiling Darling itself (darlinghq/darling e947f0d5).
#
#   docker build --network host -t xsim-darling-builder:24.04 -f runtime/DarlingBuild.Dockerfile runtime
# (--network host: on this host apt over the default bridge network timed out
# repeatedly on 2026-11-12; the image build is the only step that uses network)
#
# Package set = union of
#   * Darling e947f0d5 debian/control Build-Depends (what the official
#     0.1.20260609~noble debs were built with: CI runs mk-build-deps on it,
#     see .github/workflows/actions.yaml and ci/Debian.Dockerfile), and
#   * the Ubuntu 22.04/24.04 list in https://docs.darlinghq.org/build-instructions.html.
# Where they disagree the control file wins: it names "clang", which on noble is
# clang-18 (18.1.3); the docs name clang-15. Darling's CMakeLists.txt also picks
# "clang" first when CMAKE_C_COMPILER is not given.
# Deliberately left out: ccache (the Jenkins image has it; it does not change
# output), debhelper/devscripts (packaging only), git-lfs (only the swift
# submodule uses LFS, not part of core).
FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       cmake make ninja-build automake clang llvm-dev bison flex pkg-config \
       libfuse-dev libudev-dev libc6-dev-i386 gcc-multilib linux-headers-generic \
       libcairo2-dev libgl1-mesa-dev libglu1-mesa-dev libegl1-mesa-dev libtiff5-dev \
       libfreetype6-dev libfontconfig1-dev libelf-dev libxml2-dev libbsd-dev \
       libxrandr-dev libxcursor-dev libxkbfile-dev libgif-dev \
       libavutil-dev libavcodec-dev libavformat-dev libswresample-dev libpulse-dev \
       libdbus-1-dev libcap-dev libcap2-bin libvulkan-dev libssl-dev libstdc++-12-dev \
       python3 git curl ca-certificates file \
    && rm -rf /var/lib/apt/lists/*
# Packages every Debian package build has implicitly (debuild needs dpkg-dev and
# build-essential, which bring xz-utils, perl, patch, bzip2). Darling's ICU
# CMakeLists.txt requires the xz program; ubuntu:24.04 alone does not have it
# (configure attempt 1 failed on that, 2026-11-12).
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential dpkg-dev xz-utils bzip2 patch perl \
    && rm -rf /var/lib/apt/lists/*
# GCC 14's libstdc++ headers. The official noble debs were built on a GitHub
# Actions ubuntu-24.04 runner (their binaries embed /home/runner/work/darling/...),
# which has g++-12/13/14 installed; clang-18 then uses the newest GCC
# installation's libstdc++. The stock darlingserver contains
# vector::_M_realloc_append, which exists only from libstdc++ 14 on; with GCC
# 13's headers it becomes _M_realloc_insert and darlingserver's .text differs.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++-14-dev \
    && rm -rf /var/lib/apt/lists/*
# Record the toolchain inside the image.
RUN { clang --version; cmake --version; make --version | head -1; ld --version | head -1; \
      dpkg-query -W -f '${Package} ${Version}\n'; } > /toolchain.txt
