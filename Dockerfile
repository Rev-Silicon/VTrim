# Optional container for VTrim (ADR 0004 section 6). Docker is never required:
# native Ubuntu, WSL2 and Windows remain supported. See docs/SETUP.md.
# Verified only by the `container` job in .github/workflows/smoke.yml (workflow_dispatch).
#
# Build (from the repository root):   docker build -t vtrim .
# Run:  docker run --rm -v vtrim-results:/results vtrim vtrim doctor --require-ngspice
#
# Base image pinned by digest of the OCI image index for ubuntu:26.04, read from the
# Docker Hub registry on 2026-12-04. To refresh: HEAD
# registry-1.docker.io/v2/library/ubuntu/manifests/26.04 and read Docker-Content-Digest.
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd

ENV DEBIAN_FRONTEND=noninteractive

# Same apt ngspice as the reference platform (ubuntu-26.04, ngspice 45.2 at time of writing).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git ngspice \
    && rm -rf /var/lib/apt/lists/*

# uv pinned to 0.11.28, the version used to develop this lockfile. CI uses
# astral-sh/setup-uv@v6 with its default (latest) uv, so exact patch versions may differ.
COPY --from=ghcr.io/astral-sh/uv:0.11.28 /uv /uvx /usr/local/bin/

# Non-root user. Results go to a mountable volume path.
RUN useradd --create-home --uid 10001 vtrim \
    && mkdir -p /results /opt/venv /opt/uv-python /workspace/vtrim \
    && chown -R vtrim:vtrim /results /opt/venv /opt/uv-python /workspace

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_CORETYPE=Haswell \
    VTRIM_RESULTS_DIR=/results

USER vtrim
WORKDIR /workspace/vtrim

# Source checkout layout (v0.1 is source-checkout-only): schemas/, configs/, netlists/ are
# located relative to the repository, so the whole checkout is copied.
# The venv lives outside the workspace so a bind-mounted checkout does not hide it.
COPY --chown=vtrim:vtrim . .
RUN uv sync --locked

VOLUME ["/results"]
CMD ["vtrim", "doctor", "--require-ngspice"]
