ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE} AS builder
ARG PYTHON_PACKAGE_INDEX=https://pypi.org/simple/
ENV UV_COMPILE_BYTECODE=1 UV_COMPILE_BYTECODE_TIMEOUT=600 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY ci/tooling-requirements.txt ci/validate_build_index.py /tmp/
RUN python /tmp/validate_build_index.py "$PYTHON_PACKAGE_INDEX" \
    && PIP_INDEX_URL="$PYTHON_PACKAGE_INDEX" python -m pip install --no-cache-dir --require-hashes -r /tmp/tooling-requirements.txt
COPY pyproject.toml uv.lock ./
RUN UV_DEFAULT_INDEX="$PYTHON_PACKAGE_INDEX" uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY manage.py ./
COPY scripts/vendor.py ./scripts/vendor.py
RUN UV_DEFAULT_INDEX="$PYTHON_PACKAGE_INDEX" uv sync --frozen --no-dev \
    && python scripts/vendor.py --verify
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH
WORKDIR /app
COPY --from=builder /app /app
RUN set -eu; \
    if [ -f /etc/alpine-release ]; then \
        apk upgrade --no-cache; \
        apk add --no-cache tzdata; \
        addgroup -S -g 10001 scorecard; \
        adduser -S -D -H -u 10001 -G scorecard -h /nonexistent -s /sbin/nologin scorecard; \
    elif [ -f /etc/debian_version ]; then \
        groupadd --system --gid 10001 scorecard; \
        useradd --system --uid 10001 --gid scorecard --home-dir /nonexistent scorecard; \
    else \
        printf '%s\n' 'Unsupported runtime base: choose Debian or Alpine.' >&2; exit 1; \
    fi; \
    mkdir /app/staticfiles; chown scorecard:scorecard /app/staticfiles
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "teamscorecard.core.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers", "--forwarded-allow-ips", "*"]
