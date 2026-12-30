#!/usr/bin/env python3
"""Point the Orbit Store 1.9.7 SDK image at a ps5-payload-sdk build with firmware 14.42.

Orbit Store 1.9.7 was built with SDK v0.43. That SDK has no kernel offsets for
firmware 14.42, so the payload exits at startup with an illegal instruction.
Build the SDK from the pinned commit that adds 14.42 instead.
"""

import sys
from pathlib import Path

tree = Path(sys.argv[1])
commit = sys.argv[2]
dockerfile = tree / "tools" / "Dockerfile.sdk"

out = []
for line in dockerfile.read_text().splitlines(keepends=True):
    if line.startswith("RUN apt-get update"):
        out.append(
            "RUN apt-get update && apt-get install -y --no-install-recommends "
            "autoconf automake bash build-essential ca-certificates clang-19 cmake curl git "
            "libbz2-dev libcurl4-openssl-dev liblzma-dev libmicrohttpd-dev libssl-dev "
            "libtool lld-19 llvm-19 make perl pkg-config python3 unzip wget xz-utils zlib1g-dev zstd "
            "&& rm -rf /var/lib/apt/lists/*\n"
        )
    elif "ps5-payload-sdk.zip" in line:
        out.append(
            "RUN git init -q /tmp/sdk \\\n"
            f"    && git -C /tmp/sdk fetch -q --depth 1 https://github.com/ps5-payload-dev/sdk.git {commit} \\\n"
            "    && git -C /tmp/sdk checkout -q FETCH_HEAD \\\n"
            f"    && test \"$(git -C /tmp/sdk rev-parse HEAD)\" = \"{commit}\" \\\n"
            "    && grep -q 'case 0x14420000:' /tmp/sdk/crt/kernel.c \\\n"
            "    && make -C /tmp/sdk DESTDIR=/opt/ps5-payload-sdk clean install \\\n"
            "    && LLVM_CONFIG=/usr/bin/llvm-config-19 PS5_PAYLOAD_SDK=/opt/ps5-payload-sdk /tmp/sdk/libcxx.sh \\\n"
            "    && rm -rf /tmp/sdk\n"
        )
    else:
        out.append(line)

if out == dockerfile.read_text().splitlines(keepends=True):
    raise SystemExit("Dockerfile.sdk was not changed")
dockerfile.write_text("".join(out))
print("SDK image now builds ps5-payload-sdk", commit)
