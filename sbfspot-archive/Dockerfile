# debian:trixie-slim is a multi-arch image, so no per-architecture base has to be passed in.
FROM debian:trixie-slim AS build

ARG SBFSPOT_REF="V3.9.12"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates git g++ make \
        libbluetooth-dev libboost-date-time-dev libboost-system-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
# Upstream, unmodified, at a pinned tag. `nosql`: the archive leaves SBFspot as CSV files.
RUN git clone --depth 1 --branch "${SBFSPOT_REF}" https://github.com/SBFspot/SBFspot.git . \
    && make -C ./SBFspot nosql


FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libbluetooth3 libboost-date-time1.83.0 libboost-system1.83.0 libstdc++6 \
        python3 python3-websocket tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY --from=build /src/SBFspot/nosql/bin/SBFspot /usr/bin/sbfspot/SBFspot
COPY --from=build /src/SBFspot/date_time_zonespec.csv /usr/bin/sbfspot/date_time_zonespec.csv
COPY --from=build /src/SBFspot/TagListEN-US.txt /usr/bin/sbfspot/TagListEN-US.txt
# SBFspot's licence (CC BY-NC-SA 3.0) travels with the binary.
COPY --from=build /src/license.md /usr/share/doc/sbfspot/license.md

COPY rootfs /
RUN chmod a+x /usr/bin/sbfspot-archive

# A binary with a missing library prints no version: fail the build, not the first run.
RUN test -n "$(/usr/bin/sbfspot/SBFspot -version || true)" \
    && ! ldd /usr/bin/sbfspot/SBFspot | grep 'not found' \
    && python3 -c "import websocket" \
    && /usr/bin/sbfspot-archive --version

CMD ["/usr/bin/sbfspot-archive"]
