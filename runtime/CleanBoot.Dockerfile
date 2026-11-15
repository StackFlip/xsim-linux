FROM ubuntu:24.04 AS fuse-builder
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends cmake g++ make libfuse3-dev libbz2-dev zlib1g-dev && rm -rf /var/lib/apt/lists/*
COPY apfs-source/ /src/
RUN cmake -S /src -B /build && cmake --build /build -j12 --target apfs-fuse

FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    python3 procps strace gdb xdg-user-dirs fuse3 libfuse2t64 libfuse3-3 libbz2-1.0 libicu74 \
    libc6-i386 libstdc++6 libglib2.0-0t64 libfontconfig1 libfreetype6 libx11-6 \
    libxext6 libxrandr2 libxcursor1 libxinerama1 libxi6 libgl1 libegl1 libpulse0 \
    libavcodec60 libavformat60 libavutil58 libswresample4 libudev1 libxml2 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=fuse-builder /build/apfs-fuse /usr/local/bin/apfs-fuse
COPY darling/stage/core/ /
COPY darling/stage/system/ /
COPY darling/stage/cli/ /
COPY darling/stage/cli_gui_common/ /
COPY darling/stage/iokitd/ /
COPY darling/stage/gui/ /
COPY darling/stage/iosurface/ /
RUN ln -s ios-mount-root /ios-mount \
    && mkdir -p /usr/libexec/darling/private/var/tmp \
    && chmod 1777 /usr/libexec/darling/private/var/tmp
RUN ldconfig && groupadd --non-unique --gid 1000 xsim \
    && useradd --non-unique --uid 1000 --gid xsim --create-home xsim
USER xsim
WORKDIR /workspace
CMD ["sleep", "infinity"]
