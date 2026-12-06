# Research toolchain image (B3, #128). Every base is an official image of
# the same Debian release (trixie), referenced by digest; research-image.yml
# refuses a FROM without one. Versions match the pinned setup actions of the
# reproduce job (Python 3.12.12, Go 1.27.4, Node 24.22.3) and the site build
# (Ruby 3.2, Bundler 2.4.10, Gemfile.lock). Nothing here downloads a Go
# module: replays use _third_party/go-modules from the checkout.
FROM golang:1.27.4-trixie@sha256:0265811751813d84b20ece57dc7af6c2f9832595c5e8dc3d138f05aca9f9bf28 AS go
FROM node:24.22.3-trixie-slim@sha256:4d00acb4bcc42c454c4eb801526f7ad7f772ea3bd4fd168c5cc2e384abcbb9d4 AS node
FROM python:3.12.12-trixie@sha256:cb770de9f47e77715f13434d96f7ebaae7ad3a1f4fd9c8b338549bf99c9980ab AS python

# Ruby's full image is the base: it has the compilers some gems build with.
# Python's image is built on the same buildpack-deps:trixie layers, so its
# shared libraries are already present.
FROM ruby:3.2.11-trixie@sha256:d3bcbd845d26ae1efafcc987f641aa9ac796267b9b857e0f196a2b05070c8330

COPY --from=go /usr/local/go /usr/local/go
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=python /usr/local/bin/python3.12 /usr/local/bin/python3.12
COPY --from=python /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=python /usr/local/lib/libpython3.12.so.1.0 /usr/local/lib/libpython3.12.so.1.0
COPY --from=python /usr/local/include/python3.12 /usr/local/include/python3.12

ENV PATH=/usr/local/go/bin:$PATH \
    GOTOOLCHAIN=local \
    GOFLAGS=-mod=readonly \
    BUNDLER_VERSION=2.4.10 \
    LANG=C.UTF-8

RUN set -eux; \
    ln -s libpython3.12.so.1.0 /usr/local/lib/libpython3.12.so; \
    ln -s python3.12 /usr/local/bin/python3; \
    ln -s python3 /usr/local/bin/python; \
    ldconfig; \
    gem install --no-document bundler -v 2.4.10

# Gems at the exact versions the site builds with.
COPY Gemfile Gemfile.lock /opt/onconsensus/gems/
RUN set -eux; \
    cd /opt/onconsensus/gems; \
    bundle _2.4.10_ config set --global frozen true; \
    bundle _2.4.10_ install --jobs 4; \
    rm -rf /usr/local/bundle/cache

COPY .devcontainer/Dockerfile .devcontainer/write_image_json.py /opt/onconsensus/build/
RUN python3 -I /opt/onconsensus/build/write_image_json.py /opt/onconsensus/build/Dockerfile /etc/onconsensus/image.json

LABEL org.opencontainers.image.source="https://github.com/onConsensus/website" \
      org.opencontainers.image.description="Pinned research toolchains for replaying On Consensus evidence packages" \
      org.opencontainers.image.licenses="NOASSERTION"
