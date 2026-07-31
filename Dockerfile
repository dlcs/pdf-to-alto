FROM debian:trixie AS build

# avoid issue with packages requiring interaction (e.g. tzdata)
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y git cmake clang build-essential libfontconfig-dev

# Clone pdfalto and build from source, linking against the prebuilt static
# libraries committed in the repo's libs/ dir (linux 64 + arm64) — the same
# path upstream CI uses. install_deps.sh is skipped: it rebuilds those libs
# from scratch and is broken at v0.6.2 (its libpng mv glob also matches the
# downloaded tarball).
RUN mkdir /home/pdfalto && cd /home/pdfalto \
    && git clone https://github.com/kermitt2/pdfalto.git && cd pdfalto && git checkout v0.6.2 \
    && git submodule update --init --recursive \
    && cmake ./ && make

FROM python:3.14-slim

LABEL maintainer="Donald Gray <donald.gray@digirati.com>"
LABEL org.opencontainers.image.source=https://github.com/dlcs/pdf-to-alto
LABEL org.opencontainers.image.description="Extract ALTO from PDF"

# pdfalto is dynamically linked against fontconfig (not present in slim image)
RUN apt-get update && apt-get install -y --no-install-recommends libfontconfig1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=build  /home/pdfalto/pdfalto/pdfalto /usr/bin/pdfalto

COPY requirements.txt /opt/app/requirements.txt

WORKDIR /opt/app
RUN pip install --no-cache-dir -r requirements.txt
COPY . /opt/app

CMD ["python3", "/opt/app/monitor.py"]