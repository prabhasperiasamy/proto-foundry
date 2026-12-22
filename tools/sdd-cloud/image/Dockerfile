# syntax=docker/dockerfile:1.7
# The sdd-cloud job image (plan section 11; spec FR-01 to FR-05; tasks T004).
# Build from the repository root (Dockerfile.dockerignore decides what is sent):
#   docker build -f tools/sdd-cloud/image/Dockerfile -t sdd-cloud:local .
# Every tool is pinned. Each download is checked against a checksum written here, copied from the
# project's published release files on 8 Dec 2026 (implementation-notes.md, T004). The job runs
# the driver, workflows and prompts from the commit it restores, not from this image (FR-02).

FROM ghcr.io/astral-sh/uv:0.9.18@sha256:5713fa8217f92b80223bc83aac7db36ec80a84437dbc0d04bbc659cae030d8c9 AS uv

FROM node:24.18.0-bookworm@sha256:5711a0d445a1af54af9589066c646df387d1831a608226f4cd694fc59e745059

ARG TARGETARCH
ARG NPM_VERSION=11.16.0
ARG SPEC_KIT_VERSION=0.12.11
ARG CLAUDE_CODE_VERSION=2.1.334
ARG CLAUDE_CODE_SHA256_AMD64=38f89b5acce0c658cd0145adb53b27bcd26fa046f068d858f2df98c9f0467b05
ARG CLAUDE_CODE_SHA256_ARM64=a15c00ae43f61525d9820ba3b7c723093228dcb5ed26c1285ca9760f7c95adf9
ARG GITLEAKS_VERSION=8.30.1
ARG GITLEAKS_SHA256_AMD64=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
ARG GITLEAKS_SHA256_ARM64=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080

# System packages. Roboto is the default sans-serif font for owner screen pictures (spec R15, Q13).
# python3-yaml: the agent runs the governance scripts with this python3, and they import PyYAML, as
# the laptop's python3 has it (phase1-evidence.md, defect 3; ADR-SDDC-07).
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl fontconfig fonts-roboto git jq openssl python3 python3-yaml \
 && rm -rf /var/lib/apt/lists/*
COPY <<EOF /etc/fonts/local.conf
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <alias>
    <family>sans-serif</family>
    <prefer><family>Roboto</family></prefer>
  </alias>
</fontconfig>
EOF
RUN fc-cache -f

# npm at the version package.json names.
RUN npm install -g "npm@${NPM_VERSION}"

# uv from its official image, by digest; Spec Kit from its release tag, for every user.
COPY --from=uv /uv /uvx /usr/local/bin/
ENV UV_TOOL_DIR=/opt/uv-tools UV_TOOL_BIN_DIR=/usr/local/bin UV_PYTHON_DOWNLOADS=never
RUN uv tool install "specify-cli @ git+https://github.com/github/spec-kit.git@v${SPEC_KIT_VERSION}"

# Claude Code: the release binary, checked against the SHA-256 its release manifest publishes.
# Never a piped install script (plan section 11).
RUN case "${TARGETARCH}" in \
      amd64) platform=linux-x64; sum="${CLAUDE_CODE_SHA256_AMD64}" ;; \
      arm64) platform=linux-arm64; sum="${CLAUDE_CODE_SHA256_ARM64}" ;; \
      *) echo "no Claude Code checksum for ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /usr/local/bin/claude \
      "https://downloads.claude.ai/claude-code-releases/${CLAUDE_CODE_VERSION}/${platform}/claude" \
 && echo "${sum}  /usr/local/bin/claude" | sha256sum -c - \
 && chmod 755 /usr/local/bin/claude

# gitleaks: the release archive, checked against the release's checksums file.
RUN case "${TARGETARCH}" in \
      amd64) arch=x64; sum="${GITLEAKS_SHA256_AMD64}" ;; \
      arm64) arch=arm64; sum="${GITLEAKS_SHA256_ARM64}" ;; \
      *) echo "no gitleaks checksum for ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /tmp/gitleaks.tar.gz \
      "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${arch}.tar.gz" \
 && echo "${sum}  /tmp/gitleaks.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/gitleaks.tar.gz -C /usr/local/bin gitleaks \
 && rm /tmp/gitleaks.tar.gz

# The npm cache from the product's package.json and package-lock.json, so `npm ci` in a job
# installs from the cache, and Playwright's Chromium with its system libraries (spec R17, Q14).
# The warm node_modules is removed: the job installs its own from the restored commit.
ENV npm_config_cache=/opt/npm-cache npm_config_prefer_offline=true PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
COPY package.json package-lock.json /opt/npm-warm/
RUN cd /opt/npm-warm \
 && npm ci --ignore-scripts --no-audit --no-fund \
 && ./node_modules/.bin/playwright install --with-deps chromium \
 && rm -rf /opt/npm-warm/node_modules /var/lib/apt/lists/*

# sdd-cloud's own Python environment, with the same pins as tools/sdd-cloud/sdd-cloud.py (keep the
# two in step; ADR-SDDC-05). It is not on the agent's PATH: only the job's command uses it, and the
# driver runs with it because it has PyYAML.
RUN uv venv /opt/sdd-cloud/venv --python /usr/bin/python3 \
 && uv pip install --python /opt/sdd-cloud/venv/bin/python \
      pyyaml==6.0.4 google-cloud-storage==3.17.3 google-cloud-run==0.16.3

# The sdd-cloud code, and a pinned copy of the SDD package for the self-test and for a repository
# that lacks one (FR-02).
COPY tools/sdd-cloud/sdd_cloud /opt/sdd-cloud/sdd_cloud
COPY tools/sdd-cloud/job /opt/sdd-cloud/job
# The coordinator job's prompt (phase 4), beside sdd_cloud/ as coordinate.PROMPT expects.
COPY tools/sdd-cloud/prompts /opt/sdd-cloud/prompts
COPY tools/sdd-cloud/image/self-test.sh tools/sdd-cloud/image/run_hook_tests.py tools/sdd-cloud/image/check_agent_python.py tools/sdd-cloud/image/gitleaks-image.toml /opt/sdd-cloud/image/
COPY tools/sdd.py tools/sdd_governed.py tools/agent_stage.py /opt/sdd-cloud/sdd-package/tools/
COPY workflows /opt/sdd-cloud/sdd-package/workflows
COPY prompts /opt/sdd-cloud/sdd-package/prompts
COPY .specify /opt/sdd-cloud/sdd-package/.specify
COPY .claude /opt/sdd-cloud/sdd-package/.claude
COPY .github/hooks /opt/sdd-cloud/sdd-package/.github/hooks
COPY governance/scripts /opt/sdd-cloud/sdd-package/governance/scripts

# A non-root user. It owns the npm cache, which npm writes to at run time.
RUN useradd --create-home --uid 10001 --shell /bin/bash sdd \
 && mkdir -p /work \
 && chown -R sdd:sdd /opt/npm-cache /work

# Claude Code never updates itself in a job (implementation-notes.md, T004). No credential is set
# here: the job receives one at run time (plan section 7.3).
ENV DISABLE_UPDATES=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    SDD_PIN_NODE=24.18.0 \
    SDD_PIN_NPM=${NPM_VERSION} \
    SDD_PIN_UV=0.9.18 \
    SDD_PIN_SPEC_KIT=${SPEC_KIT_VERSION} \
    SDD_PIN_CLAUDE_CODE=${CLAUDE_CODE_VERSION} \
    SDD_PIN_GITLEAKS=${GITLEAKS_VERSION} \
    SDD_PIN_PLAYWRIGHT=1.65.1

USER sdd
WORKDIR /work
RUN /opt/sdd-cloud/image/self-test.sh

# The job's command (plan section 6). Cloud Run passes the run and feature as overrides.
CMD ["/opt/sdd-cloud/venv/bin/python", "/opt/sdd-cloud/job/entrypoint.py"]
