FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    python3 procps strace gdb fuse3 libfuse2t64 libfuse3-3 libbz2-1.0 libicu74 \
    libc6-i386 libstdc++6 libglib2.0-0t64 libfontconfig1 libfreetype6 libx11-6 \
    libxext6 libxrandr2 libxcursor1 libxinerama1 libxi6 libgl1 libegl1 libpulse0 \
    libavcodec60 libavformat60 libavutil58 libswresample4 libudev1 libxml2 \
    && rm -rf /var/lib/apt/lists/*
COPY darling/stage/core/ /
COPY darling/stage/system/ /
COPY darling/stage/cli/ /
COPY darling/stage/cli_gui_common/ /
COPY darling/stage/iokitd/ /
COPY darling/stage/gui/ /
COPY darling/stage/iosurface/ /
RUN ldconfig && groupadd --non-unique --gid 1000 xsim \
    && useradd --non-unique --uid 1000 --gid xsim --create-home xsim
USER xsim
WORKDIR /workspace
CMD ["sleep", "infinity"]
