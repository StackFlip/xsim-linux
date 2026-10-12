FROM ubuntu:24.04@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55

# Build only the Linux kernel server. This image contains no Apple binaries.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       clang-18 cmake ninja-build bison flex build-essential python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace
