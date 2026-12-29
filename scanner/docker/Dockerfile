FROM ghcr.io/astral-sh/uv:python3.15-trixie-slim AS build

# Compile bytecode and enable caching
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#compiling-bytecode
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#caching
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

# Disable Python downloads as the system Python interpreter instead
ENV UV_PYTHON_DOWNLOADS=0

# Do not install development dependencies
ENV UV_NO_DEV=1

# Set Tini version
# Ref: https://github.com/krallin/tini?tab=readme-ov-file#using-tini
ENV TINI_VERSION=v0.19.0

ADD https://github.com/krallin/tini/releases/download/${TINI_VERSION}/tini /tini

# "scanner" is used here because we are copying venvs
# So we need both stages to be consistent to prevent broken-shebangs
WORKDIR /scanner/

COPY pyproject.toml uv.lock /scanner/

# Install dependencies through lockfile
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project

# Add project source code
COPY ./src /scanner

# Install the rest (this allows for optimal caching)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

FROM python:3.15-slim-trixie

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/scanner
ENV HOME=/tmp

# Set up non-root user
RUN groupadd --system --gid 999 scanner \
 && useradd --system --gid 999 --uid 999 --no-create-home scanner

# Copy the scanner from the builder
COPY --from=build /scanner /scanner
COPY --from=build --chmod=+x /tini /tini

WORKDIR /scanner/

# Place executables in the environment at the front of the path
ENV PATH="/scanner/.venv/bin:$PATH"

# Use non-root user
USER scanner

# Setup tini
ENTRYPOINT ["/tini", "--"]

CMD ["python", "main.py"]

LABEL org.opencontainers.image.title="frc-scouting"
LABEL org.opencontainers.image.description="A QR code generating scouting application for FRC 5507"
LABEL org.opencontainers.image.licenses="Unknown"
LABEL org.opencontainers.image.source="https://github.com/No767/frc-scouting"
