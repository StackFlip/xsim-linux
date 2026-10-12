FROM ubuntu:24.04

# Build with the official release's deb directory as the context.
# Keep Darling's setuid launcher and mount operations inside the container.
COPY *.deb /tmp/darling-debs/
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       /tmp/darling-debs/darling-core_*.deb \
       /tmp/darling-debs/darling-system_*.deb \
       /tmp/darling-debs/darling-cli_*.deb \
       /tmp/darling-debs/darling-cli-gui-common_*.deb \
       /tmp/darling-debs/darling-cli-python2-common_*.deb \
       /tmp/darling-debs/darling-cli-devenv-gui-common_*.deb \
       /tmp/darling-debs/darling-cli-devenv-gui-stubs-common_*.deb \
       /tmp/darling-debs/darling-gui_*.deb \
       /tmp/darling-debs/darling-gui-stubs_*.deb \
       /tmp/darling-debs/darling-iokitd_*.deb \
       /tmp/darling-debs/darling-iosurface_*.deb \
       procps strace gdb libfuse3-3 fuse3 \
    && rm -rf /var/lib/apt/lists/* /tmp/darling-debs
ARG XSIM_UID=1000
ARG XSIM_GID=1000
RUN groupadd --non-unique --gid "$XSIM_GID" xsim \
    && useradd --non-unique --uid "$XSIM_UID" --gid xsim --create-home xsim
USER xsim
WORKDIR /workspace
ENV DPREFIX=/workspace/.cache/darling-prefix
CMD ["sleep", "infinity"]
