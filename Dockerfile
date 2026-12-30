FROM debian:trixie

ARG SDK_COMMIT=dfcd88c5b30c6afd60a8ee771e46fef23e6a6aa0
ARG DENO_VERSION=v2.9.10
ARG RUST_VERSION=1.100.0

ENV DEBIAN_FRONTEND=noninteractive \
    PS5_PAYLOAD_SDK=/opt/ps5-payload-sdk \
    LLVM_CONFIG=/usr/bin/llvm-config-19 \
    RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    PATH=/usr/local/cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

RUN apt-get update && apt-get install -y --no-install-recommends \
      autoconf \
      automake \
      bash \
      build-essential \
      ca-certificates \
      clang-19 \
      cmake \
      curl \
      git \
      libbz2-dev \
      libcurl4-openssl-dev \
      liblzma-dev \
      libmicrohttpd-dev \
      libssl-dev \
      libtool \
      lld-19 \
      llvm-19 \
      make \
      perl \
      pkg-config \
      python3 \
      unzip \
      wget \
      xz-utils \
      zlib1g-dev \
      zstd \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL "https://github.com/denoland/deno/releases/download/${DENO_VERSION}/deno-x86_64-unknown-linux-gnu.zip" -o /tmp/deno.zip \
    && unzip -q /tmp/deno.zip -d /usr/local/bin \
    && rm /tmp/deno.zip \
    && deno --version

RUN curl -fsSL https://sh.rustup.rs | sh -s -- -y --no-modify-path --profile minimal --default-toolchain none \
    && rustup toolchain install "${RUST_VERSION}" --profile minimal --component rust-src \
    && rustup default "${RUST_VERSION}" \
    && rustc --version \
    && cargo --version

RUN git init -q /tmp/sdk \
    && git -C /tmp/sdk fetch -q --depth 1 https://github.com/ps5-payload-dev/sdk.git "${SDK_COMMIT}" \
    && git -C /tmp/sdk checkout -q FETCH_HEAD \
    && test "$(git -C /tmp/sdk rev-parse HEAD)" = "${SDK_COMMIT}" \
    && grep -q 'case 0x14420000:' /tmp/sdk/crt/kernel.c \
    && make -C /tmp/sdk DESTDIR="${PS5_PAYLOAD_SDK}" clean install \
    && LLVM_CONFIG=/usr/bin/llvm-config-19 /tmp/sdk/libcxx.sh \
    && echo "${SDK_COMMIT}" > "${PS5_PAYLOAD_SDK}/SDK_COMMIT" \
    && rm -rf /tmp/sdk

COPY check_elf.py /usr/local/bin/check_elf.py
WORKDIR /work
