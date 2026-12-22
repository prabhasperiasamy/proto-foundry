"""Which environment variables carry the Claude credential in each auth mode (plan section 7.3;
ADR-SDDC-08; tasks T019).

Terraform gives the job one mode's variables. The job keeps that mode's and removes every other
Claude credential first, because an API key in the environment is used whenever it is present, so
a second credential left behind would change which account pays.
"""
from __future__ import annotations

CREDENTIALS_BY_MODE = {
    "api_key": ("ANTHROPIC_API_KEY",),
    "oauth_token": ("CLAUDE_CODE_OAUTH_TOKEN",),
    "vertex": ("CLAUDE_CODE_USE_VERTEX", "CLOUD_ML_REGION", "ANTHROPIC_VERTEX_PROJECT_ID"),
}

# The secret each mode reads its value from (terraform/secrets.tf). Vertex uses the service account.
SECRET_BY_MODE = {"api_key": "sdd-claude-api-key", "oauth_token": "sdd-claude-oauth-token", "vertex": None}

# Other ways Claude Code can be signed in, which a job never uses.
OTHER_CREDENTIALS = ("ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK")


def mode_in(env: dict) -> str | None:
    """The mode whose first variable is set, in the order of CREDENTIALS_BY_MODE, or None."""
    for mode, variables in CREDENTIALS_BY_MODE.items():
        if env.get(variables[0]):
            return mode
    return None


def keep_only(env: dict, mode: str | None) -> dict:
    """A copy of `env` with every Claude credential variable removed except those of `mode`."""
    kept = CREDENTIALS_BY_MODE.get(mode, ())
    removed = {name for variables in CREDENTIALS_BY_MODE.values() for name in variables} | set(OTHER_CREDENTIALS)
    return {name: value for name, value in env.items() if name in kept or name not in removed}
