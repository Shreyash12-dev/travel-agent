"""Settings read from .env (Backend Guide section 4). Keys mirror .env.example one to one."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

MODEL_NAMES: tuple[str, ...] = ("crowd", "delay", "eta", "safety", "lastmile", "fare", "rank")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", protected_namespaces=()
    )

    # App
    app_name: str = "AI Multimodal Travel Decision Agent"
    app_version: str = "0.1.0"
    app_env: str = "dev"  # dev | staging | prod: outside dev the secrets must be real
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://localhost:8081"
    registry_path: str = "models_cache/registry.json"

    # ML serving
    model_base_url: str = "http://127.0.0.1:9000"  # not "localhost": IPv6 first costs ~300 ms
    model_timeout_ms: int = 300
    use_stub_crowd: bool = True
    use_stub_delay: bool = True
    use_stub_eta: bool = True
    use_stub_safety: bool = True
    use_stub_lastmile: bool = True
    use_stub_fare: bool = False
    use_stub_rank: bool = True

    # Services
    otp_url: str = "http://localhost:8080"
    otp_timeout_ms: int = 5000  # one OTP plan query; routing is slower than a model batch
    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql+asyncpg://travel:travel@localhost:5432/travel"

    # External APIs
    llm_api_key: str = ""
    llm_provider: str = "gemini"  # app/clients/llm_client.py; another provider plugs in there
    llm_model: str = "gemini-3.5-flash-lite"  # fastest measured: median ~1.4 s per parse
    llm_thinking_level: str = "minimal"  # "" = the model's default (slower here)
    # hard limit on one LLM call (no Gemini model answered under 1 s, so not the 600 ms budget);
    # the conversation node never runs past the global deadline either
    llm_timeout_ms: int = 1500
    traffic_api_key: str = ""
    weather_api_key: str = ""

    # Language services
    asr_url: str = "http://localhost:9100"
    tts_url: str = "http://localhost:9200"
    translate_url: str = "http://localhost:9300"

    # Auth / demo
    jwt_secret: str = "change-me"
    phone_hash_salt: str = "change-me-too"
    access_token_min: int = 15
    refresh_token_days: int = 30
    otp_ttl_s: int = 300
    demo_mode: bool = True
    demo_otp: str = "123456"
    plan_rate_limit_per_min: int = 30
    voice_enabled: bool = False
    voice_dir: str = "voice_uploads"  # local folder, not in Git; files are deleted after 24 h
    voice_max_bytes: int = 5 * 1024 * 1024
    voice_max_seconds: float = 30.0
    voice_url_ttl_h: int = 24

    # Places search: gazetteer first; the outside geocoder only when enabled (off by default)
    geocoder_enabled: bool = False
    geocoder_url: str = "https://nominatim.openstreetmap.org"
    geocoder_timeout_ms: int = 1500
    geocode_cache_ttl_s: int = 24 * 3600

    # Decision parameters
    default_slack_min: int = 15
    calibrated_p_on_time: bool = False
    crowd_weight_threshold: float = 0.15
    max_extra_wait_min: int = 10
    walk_speed_m_per_min: int = 80
    min_p_on_time: float = 0.7  # applied only when the request has arrive_by (Agent 2 step 6)

    # Orchestrator latency budget (Backend Guide section 12): each node's timeout, in ms
    budget_conversation_ms: int = 600
    budget_route_planner_ms: int = 400
    # one retry after a route-planner timeout (cold OTP), inside the global deadline (R3)
    budget_route_planner_retry_ms: int = 1000
    budget_last_mile_scoring_ms: int = 500  # the parallel fork plus finishing the scores
    budget_next_bus_ms: int = 200
    budget_decision_ms: int = 300
    budget_display_ms: int = 200  # stop and route names from Postgres (O3)
    deadline_ms: int = 1800  # after this, optional work is skipped (section 8)

    def startup_problems(self) -> list[str]:
        """Why the app must not start (section 13): a default or short JWT_SECRET.

        Allowed only for the local demo: DEMO_MODE=true and APP_ENV=dev. app/main.py refuses to
        build the app when this list is not empty.
        """
        if self.demo_mode and self.app_env == "dev":
            return []
        problems: list[str] = []
        if self.jwt_secret == "change-me":
            problems.append(
                "JWT_SECRET is the default 'change-me' (set a random secret of 32+ characters)"
            )
        elif len(self.jwt_secret) < 32:
            problems.append(
                f"JWT_SECRET has {len(self.jwt_secret)} characters; at least 32 characters are "
                "needed"
            )
        return problems

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def use_stub(self, model: str) -> bool:
        """USE_STUB_<MODEL> flag; unknown model names raise so a typo cannot silently hit a stub."""
        if model not in MODEL_NAMES:
            raise ValueError(f"unknown model {model!r}; expected one of {MODEL_NAMES}")
        return bool(getattr(self, f"use_stub_{model}"))

    def stub_flags(self) -> dict[str, bool]:
        return {m: self.use_stub(m) for m in MODEL_NAMES}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
