"""Runtime settings, read from environment variables (or a local .env file)."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # The agent team runs on the Claude Messages API (official Anthropic SDK).
    # Deliberately not named anthropic_base_url: settings read same-named env vars, and some
    # sandboxes set ANTHROPIC_BASE_URL for their own use, which would redirect our calls.
    claude_api_base_url: str = "https://api.anthropic.com"
    anthropic_api_key: SecretStr | None = None
    # Thinking counts toward it, and the 5.6 tokenizer uses about 30% more tokens: leave room.
    anthropic_max_tokens: int = 32_000

    # One model and effort per agent, configurable so they can follow model releases without code
    # changes. Cheap, fast models where the job is reading; the strongest where it is judgement.
    triager_model: str = "claude-sonnet-5-6"
    triager_effort: Effort = "low"
    reproducer_model: str = "claude-opus-5-6"
    reproducer_effort: Effort = "high"
    reviewer_model: str = "claude-opus-5-6"
    reviewer_effort: Effort = "high"
    reporter_model: str = "claude-sonnet-5-6"
    reporter_effort: Effort = "low"

    # Retries with exponential backoff on overload / rate-limit / server errors (429, 5xx).
    model_retry_attempts: int = 6

    # Only checkouts under this directory may be searched or have tests run in them.
    workspace_root: str = "workspace"
    # Hard caps on tool calls: the triager's per run (it over-searched when only instructed), the
    # reproducer's per round and the reviewer's per review.
    triager_max_tool_calls: int = 8
    reproducer_max_tool_calls: int = 12
    reviewer_max_tool_calls: int = 6  # read_file and try_fix
    # Where reproduction tests run. "docker": a container with no network, a non-root user,
    # read-only mounts and resource limits (see tools/isolation.py). "local": this machine.
    sandbox: Literal["local", "docker"] = "local"
    sandbox_image: str = "mirror.gcr.io/library/debian:bookworm-slim"
    sandbox_memory: str = "1g"
    sandbox_cpus: str = "1"
    sandbox_pids: int = 256
    # uv's standalone Python builds live here; checkouts for the docker sandbox are built on
    # them so the container needs nothing installed (UV_PYTHON_INSTALL_DIR).
    python_install_dir: str = "/opt/uv-python"
    # Standalone Node.js builds for JavaScript checkouts, mounted read-only in the docker sandbox.
    node_install_dir: str = "/opt/node"
    # A reproduction must fail on every one of these runs to count (flakiness guard).
    repro_runs: int = 3
    test_timeout_s: int = 120
    # Reproducer <-> reviewer rounds before giving up on an issue.
    max_repro_attempts: int = 4

    # Hard per-run limits on model calls and tokens (backtests, shadow runs and the service).
    backtest_max_llm_calls: int = 40
    backtest_max_tokens: int = 400_000
    # Run-wide spend cap in US dollars, estimated from token counts and backtest/pricing.py.
    # A case only starts if its worst-case cost still fits under the cap.
    backtest_max_usd: float | None = None

    # Webhook service (service/). The secret is required: the app refuses to start without it.
    github_webhook_secret: SecretStr | None = None
    # A maintainer adds this label to approve posting the stored reproduction as a comment.
    approve_label: str = "issue-to-repro:approved"
    # GitHub App credentials for `serve` (the private key is the app's PEM, kept out of git).
    github_app_id: str | None = None
    github_app_private_key: SecretStr | None = None
    # Where the service keeps drafts.
    service_data_dir: str = "workspace/service"

    # Optional; raises GitHub's API rate limit. Public issues work without it.
    github_token: SecretStr | None = None

    @property
    def models(self) -> str:
        """The team's models in pipeline order, so runs on different models stay apart."""
        return (
            f"{self.triager_model}/{self.reproducer_model}/"
            f"{self.reviewer_model}/{self.reporter_model}"
        )


def get_settings() -> Settings:
    return Settings()
