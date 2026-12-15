import os
from pathlib import Path
from typing import Annotated, Literal

from axa_fr_app_settings import ConfigurationBuilder, StrictSettingsModel
from pydantic import Field, SecretStr, model_validator

type Role = Literal[
    "api", "knowledge", "embedding", "assistant", "po", "reviewer", "manager", "developer", "qa",
]
Positive = Annotated[int, Field(gt=0)]


class DatabaseSettings(StrictSettingsModel):
    dsn: SecretStr
    pool_size: Positive


class GatewaySettings(StrictSettingsModel):
    base_url: str
    dashboard_url: str
    timeout: Positive
    enqueue_timeout: Positive
    sync_retry_delays: tuple[Positive, ...]


class ModelsSettings(StrictSettingsModel):
    llm_url: str
    llm_name: str
    llm_key: SecretStr = SecretStr("local")
    code_llm_url: str | None = None
    code_llm_name: str | None = None
    embedding_name: str
    embedding_path: Path
    threads: Positive
    max_tokens: Positive
    tool_budget: Positive


class KnowledgeSettings(StrictSettingsModel):
    max_upload_bytes: Positive
    chunk_words: Positive
    overlap_words: Annotated[int, Field(ge=0)]
    batch_size: Positive
    search_limit: Positive
    data_files: bool
    file_ttl_ms: Positive

    @model_validator(mode="after")
    def check_overlap(self) -> KnowledgeSettings:
        if self.overlap_words >= self.chunk_words:
            raise ValueError("overlap_words must be smaller than chunk_words")
        return self


class GitHubSettings(StrictSettingsModel):
    repository: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")]
    default_branch: Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9._/-]*$")]
    project_id: str | None
    token: SecretStr | None = None
    mcp_enabled: bool = False
    campaign: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,48}$")]
    api_url: str
    request_timeout: Positive


class DeliverySettings(StrictSettingsModel):
    queue_batch: Positive
    lease_seconds: Positive
    max_attempts: Positive
    item_budget: Positive
    developer_enabled: bool
    remote_verifier: bool = False
    copilot_runtime: Path
    code_tool_budget: Positive
    container_command: str
    container_host: str | None = None
    copilot_timeout: Positive
    repairs: Annotated[int, Field(ge=0, le=3)]
    checks: tuple[str, ...]
    code_timeout: Positive
    verifier_image: str


class WebSettings(StrictSettingsModel):
    directory: Path
    workshop_url: str
    jaeger_url: str
    mlflow_url: str
    grafana_url: str


class TelemetrySettings(StrictSettingsModel):
    endpoint: str | None


class AppSettings(StrictSettingsModel):
    role: Role
    database: DatabaseSettings
    gateway: GatewaySettings
    models: ModelsSettings
    knowledge: KnowledgeSettings
    github: GitHubSettings
    delivery: DeliverySettings
    web: WebSettings
    telemetry: TelemetrySettings


def load_settings() -> AppSettings:
    profile = os.environ.get("PENGUIN_PROFILE", "local")
    if profile not in {"local", "test", "kubernetes"}:
        raise ValueError(f"Unknown settings profile {profile!r}")
    root = Path(__file__).resolve().parents[2]
    runtime = root / ".local/copilot-current"
    if runtime.is_file():
        os.environ.setdefault("PENGUIN__DELIVERY__COPILOT_RUNTIME", str(root / runtime.read_text().strip()))
    return (
        ConfigurationBuilder(AppSettings)
        .add_yaml_file(str(root / "settings.yaml"))
        .add_yaml_file(str(root / f"settings.{profile}.yaml"), optional=True)
        .add_environment_variables(prefix="PENGUIN__", nested_delimiter="__")
        .build()
    )
