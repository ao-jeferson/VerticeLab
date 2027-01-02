# Imagem da demo pública: host fictício, gateway e seed num binário só.
# Public demo image: fictional host, gateway and seed in a single binary.
FROM rust:1-slim AS build
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends pkg-config \
    && rm -rf /var/lib/apt/lists/*
COPY demo/Cargo.toml demo/Cargo.lock* ./
COPY demo/src ./src
RUN cargo build --release --locked || cargo build --release

FROM debian:bookworm-slim
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin demo
COPY --from=build /build/target/release/verticelab-demo /usr/local/bin/verticelab-demo
USER 10001:10001
ENTRYPOINT ["verticelab-demo"]
CMD ["gateway"]
