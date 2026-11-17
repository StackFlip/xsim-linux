#!/bin/sh
exec /perf-libs/ld-linux-x86-64.so.2 --library-path /perf-libs /host-perf "$@"
