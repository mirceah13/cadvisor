"""
Configuration Settings
"""
from typing import List, Optional, Union
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, validator, field_validator, model_validator
import os
import json


class Settings(BaseSettings):
    """Application settings"""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore"
    )
    
    # Application
    APP_NAME: str = "CADVisor"
    ENVIRONMENT: str = Field(default="development", env="ENVIRONMENT")
    DEBUG: bool = Field(default=False, env="DEBUG")
    # Logs every SQL statement with its parameters (password hashes, tokens): opt-in only
    SQL_ECHO: bool = Field(default=False, env="SQL_ECHO")
    LOG_LEVEL: str = Field(default="info", env="LOG_LEVEL")
    
    # API
    API_HOST: str = Field(default="0.0.0.0", env="API_HOST")
    API_PORT: int = Field(default=8000, env="API_PORT")
    API_WORKERS: int = Field(default=4, env="API_WORKERS")
    
    # Database
    DATABASE_URL: str = Field(..., env="DATABASE_URL")
    DB_POOL_SIZE: int = Field(default=20, env="DB_POOL_SIZE")
    DB_MAX_OVERFLOW: int = Field(default=40, env="DB_MAX_OVERFLOW")
    
    # Redis
    REDIS_URL: str = Field(..., env="REDIS_URL")
    
    # Security
    JWT_SECRET: str = Field(..., env="JWT_SECRET")
    JWT_ALGORITHM: str = Field(default="HS256", env="JWT_ALGORITHM")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, env="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, env="JWT_REFRESH_TOKEN_EXPIRE_DAYS")
    
    SESSION_SECRET: str = Field(..., env="SESSION_SECRET")
    
    # Password hashing (Argon2)
    PASSWORD_HASH_TIME_COST: int = Field(default=2, env="PASSWORD_HASH_TIME_COST")
    PASSWORD_HASH_MEMORY_COST: int = Field(default=65536, env="PASSWORD_HASH_MEMORY_COST")
    PASSWORD_HASH_PARALLELISM: int = Field(default=4, env="PASSWORD_HASH_PARALLELISM")
    
    # CORS - stored as string, converted to list via property
    cors_origins_str: str = Field(
        default="http://localhost:3000",
        validation_alias="CORS_ORIGINS"
    )
    CORS_CREDENTIALS: bool = Field(default=True, env="CORS_CREDENTIALS")
    
    @property
    def CORS_ORIGINS(self) -> List[str]:
        """Parse CORS_ORIGINS from string to list"""
        v = self.cors_origins_str
        # Handle empty string
        if not v or v.strip() == "":
            return ["http://localhost:3000"]
        # Try JSON first
        try:
            parsed = json.loads(v)
            return parsed if isinstance(parsed, list) else [str(parsed)]
        except json.JSONDecodeError:
            # Fallback to comma-separated
            return [origin.strip() for origin in v.split(',') if origin.strip()]
    
    # Trusted hosts (production)
    ALLOWED_HOSTS: List[str] = Field(default=["*"], env="ALLOWED_HOSTS")
    
    # Rate limiting
    RATE_LIMIT_AUTH_PER_MINUTE: int = Field(default=5, env="RATE_LIMIT_AUTH_PER_MINUTE")
    RATE_LIMIT_API_PER_MINUTE: int = Field(default=100, env="RATE_LIMIT_API_PER_MINUTE")
    
    # MinIO/S3 Storage
    MINIO_ENDPOINT: str = Field(..., env="MINIO_ENDPOINT")
    MINIO_EXTERNAL_ENDPOINT: str = Field(default="localhost:9002", env="MINIO_EXTERNAL_ENDPOINT")
    MINIO_ROOT_USER: Optional[str] = Field(default=None, env="MINIO_ROOT_USER")
    MINIO_ROOT_PASSWORD: Optional[str] = Field(default=None, env="MINIO_ROOT_PASSWORD")
    MINIO_ACCESS_KEY: Optional[str] = Field(default=None, env="MINIO_ACCESS_KEY")
    MINIO_SECRET_KEY: Optional[str] = Field(default=None, env="MINIO_SECRET_KEY")
    MINIO_USE_SSL: bool = Field(default=False, env="MINIO_USE_SSL")
    MINIO_BUCKET_NAME: str = Field(default="buildguard-files", env="MINIO_BUCKET_NAME")
    MINIO_REGION: str = Field(default="us-east-1", env="MINIO_REGION")
    
    # A local model you run yourself (only with LLM_PROVIDER=ollama); the stack no longer ships one
    OLLAMA_BASE_URL: str = Field(default="http://host.docker.internal:11434", env="OLLAMA_BASE_URL")
    DEFAULT_LLM_MODEL: str = Field(default="mistral:7b-instruct", env="DEFAULT_LLM_MODEL")
    # Which model runs the compliance checks:
    #   "anthropic" (default) - a hosted Claude model. Facts read from the drawings and the
    #                           regulation excerpts are sent to Anthropic's API.
    #   "ollama"              - the local model above. Nothing leaves the machine, but a small
    #                           model on a small context window finds very little.
    LLM_PROVIDER: str = Field(default="openai", env="LLM_PROVIDER")  # openai | anthropic | ollama
    OPENAI_MODEL: str = Field(default="gpt-6.2-sol", env="OPENAI_MODEL")
    OPENAI_EFFORT: str = Field(default="medium", env="OPENAI_EFFORT")
    # Run single checks on another model or effort, as JSON of check type -> changes, e.g.
    #   {"fire_safety": {"effort": "high"}, "accessibility": {"model": "gpt-6.1-terra"}}
    # See docs/model-strategy.md; change it on the evidence of scripts/run_eval.py.
    MODEL_PLAN: Optional[str] = Field(default=None, env="MODEL_PLAN")
    # Text embeddings for the knowledge base: openai | jina
    EMBEDDING_PROVIDER: str = Field(default="openai", env="EMBEDDING_PROVIDER")
    OPENAI_EMBEDDING_MODEL: str = Field(default="text-embedding-3-small", env="OPENAI_EMBEDDING_MODEL")
    ANTHROPIC_MODEL: str = Field(default="claude-opus-5-6", env="ANTHROPIC_MODEL")
    # low | medium | high | xhigh | max: how hard the hosted model thinks before answering
    ANTHROPIC_EFFORT: str = Field(default="high", env="ANTHROPIC_EFFORT")
    # Tokens the local model can hold at once (ollama only). Raise it only if the model
    # server has the memory.
    LLM_CONTEXT_WINDOW: int = Field(default=4096, env="LLM_CONTEXT_WINDOW")

    # Jina AI embeddings (free tier — https://jina.ai)
    JINA_API_KEY: Optional[str] = Field(default=None, env="JINA_API_KEY")
    
    # Autodesk Platform Services (APS) - for DWG conversion
    APS_CLIENT_ID: Optional[str] = Field(default=None, env="APS_CLIENT_ID")
    APS_CLIENT_SECRET: Optional[str] = Field(default=None, env="APS_CLIENT_SECRET")
    
    # Resolved MinIO credentials (accepts either naming convention)
    @property
    def minio_access_key(self) -> str:
        return self.MINIO_ROOT_USER or self.MINIO_ACCESS_KEY or ""
    
    @property
    def minio_secret_key(self) -> str:
        return self.MINIO_ROOT_PASSWORD or self.MINIO_SECRET_KEY or ""
    
    @property
    def MINIO_BUCKET(self) -> str:
        return self.MINIO_BUCKET_NAME
    
    # File processing
    MAX_UPLOAD_SIZE_BYTES: int = Field(default=2147483648, env="MAX_UPLOAD_SIZE_BYTES")  # 2GB
    PRESIGNED_URL_EXPIRY: int = Field(default=900, env="PRESIGNED_URL_EXPIRY")  # 15 minutes
    ALLOWED_MIME_TYPES: str = Field(
        default="application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,image/png,image/jpeg,application/ifc,image/vnd.dxf,application/dxf",
        env="ALLOWED_MIME_TYPES"
    )
    
    # File scanning
    ENABLE_FILE_SCANNING: bool = Field(default=False, env="ENABLE_FILE_SCANNING")
    CLAMAV_HOST: str = Field(default="clamav", env="CLAMAV_HOST")
    CLAMAV_PORT: int = Field(default=3310, env="CLAMAV_PORT")
    
    # AI Service
    
    # Celery
    CELERY_BROKER_URL: str = Field(default="redis://redis:6379/0", env="CELERY_BROKER_URL")
    CELERY_RESULT_BACKEND: str = Field(default="redis://redis:6379/0", env="CELERY_RESULT_BACKEND")

    # Billing
    BILLING_PROVIDER: str = Field(default="mock", env="BILLING_PROVIDER")
    STRIPE_SECRET_KEY: Optional[str] = Field(default=None, env="STRIPE_SECRET_KEY")
    STRIPE_WEBHOOK_SECRET: Optional[str] = Field(default=None, env="STRIPE_WEBHOOK_SECRET")
    # The recurring prices created in Stripe for each paid plan (price_...)
    STRIPE_PRICE_PRO: Optional[str] = Field(default=None, env="STRIPE_PRICE_PRO")
    STRIPE_PRICE_ENTERPRISE: Optional[str] = Field(default=None, env="STRIPE_PRICE_ENTERPRISE")
    # After a failed payment, how long an organization can go on working before new work is refused
    BILLING_GRACE_DAYS: int = Field(default=7, env="BILLING_GRACE_DAYS")
    DEFAULT_TRIAL_DAYS: int = Field(default=14, env="DEFAULT_TRIAL_DAYS")
    
    # Email
    SMTP_ENABLED: bool = Field(default=False, env="SMTP_ENABLED")
    SMTP_HOST: str = Field(default="mailpit", env="SMTP_HOST")
    SMTP_PORT: int = Field(default=1025, env="SMTP_PORT")
    SMTP_USER: Optional[str] = Field(default=None, env="SMTP_USER")
    SMTP_PASSWORD: Optional[str] = Field(default=None, env="SMTP_PASSWORD")
    SMTP_FROM: str = Field(default="noreply@cadvisor.local", env="SMTP_FROM")
    SMTP_TLS: bool = Field(default=False, env="SMTP_TLS")
    FRONTEND_URL: str = Field(default="http://localhost:3000", env="FRONTEND_URL")
    
    # Data retention
    SOFT_DELETE_RETENTION_DAYS: int = Field(default=90, env="SOFT_DELETE_RETENTION_DAYS")
    # Off by default: when on, the stored copy of a file deleted more than
    # SOFT_DELETE_RETENTION_DAYS ago is removed for good by a daily job.
    PURGE_DELETED_FILES: bool = Field(default=False, env="PURGE_DELETED_FILES")
    AUDIT_LOG_RETENTION_DAYS: int = Field(default=365, env="AUDIT_LOG_RETENTION_DAYS")
    # How long a deleted organization can still be restored by an owner before it is removed for good
    ORG_DELETION_GRACE_DAYS: int = Field(default=30, env="ORG_DELETION_GRACE_DAYS")

    # Hardening (app.core.hardening)
    # The largest request body a route that is not an upload accepts
    MAX_JSON_BODY_BYTES: int = Field(default=1024 * 1024, env="MAX_JSON_BODY_BYTES")
    # Multiplies the per-minute limits on expensive actions; 0 is read as "one a minute"
    THROTTLE_FACTOR: float = Field(default=1.0, env="THROTTLE_FACTOR")
    # Where unhandled errors are announced (a chat webhook), besides the log
    ERROR_WEBHOOK_URL: Optional[str] = Field(default=None, env="ERROR_WEBHOOK_URL")
    # Minutes after which work that never finished is marked failed
    STUCK_WORK_MINUTES: int = Field(default=90, env="STUCK_WORK_MINUTES")
    
    @model_validator(mode="after")
    def refuse_insecure_production(self):
        """Fail fast instead of starting a production API with development settings."""
        if self.ENVIRONMENT.lower() != "production":
            return self
        problems = []
        if self.DEBUG:
            problems.append("DEBUG must be false")
        if self.SQL_ECHO:
            problems.append("SQL_ECHO must be false")
        if len(self.JWT_SECRET) < 32 or self.JWT_SECRET.startswith("generate_"):
            problems.append("JWT_SECRET must be a random value of at least 32 characters")
        if len(self.SESSION_SECRET) < 32 or self.SESSION_SECRET.startswith("generate_"):
            problems.append("SESSION_SECRET must be a random value of at least 32 characters")
        elif self.SESSION_SECRET == self.JWT_SECRET:
            problems.append("SESSION_SECRET and JWT_SECRET must differ")
        origins = self.CORS_ORIGINS
        if any(o == "*" or "localhost" in o or "127.0.0.1" in o or not o.startswith("https://") for o in origins):
            problems.append("CORS_ORIGINS must list the web app's https address only (no *, no localhost)")
        if "localhost" in self.FRONTEND_URL or not self.FRONTEND_URL.startswith("https://"):
            problems.append("FRONTEND_URL must be the web app's https address (it goes into emailed links)")
        if "minioadmin" in (self.minio_access_key, self.minio_secret_key) or not self.minio_secret_key:
            problems.append("storage credentials must be set and not the MinIO defaults")
        if problems:
            raise ValueError("Insecure production configuration: " + "; ".join(problems))
        return self

    def production_warnings(self) -> List[str]:
        """
        Settings a production API can start with but that an operator should
        have chosen on purpose. Logged at startup; empty outside production.
        """
        if self.ENVIRONMENT.lower() != "production":
            return []
        warnings = []
        if self.ALLOWED_HOSTS == ["*"]:
            warnings.append("ALLOWED_HOSTS is *: any Host header is accepted. Set it to the API's own hostname.")
        if not self.SMTP_ENABLED:
            warnings.append("SMTP_ENABLED is false: invitations, email confirmation and password resets are not sent.")
        if self.BILLING_PROVIDER == "mock":
            warnings.append("BILLING_PROVIDER is mock: plans cannot be bought, and upgrades answer 501.")
        if self.BILLING_PROVIDER == "stripe":
            missing = [name for name in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_PRO")
                       if not getattr(self, name)]
            if missing:
                warnings.append(f"BILLING_PROVIDER is stripe but {', '.join(missing)} is not set: plans cannot be bought.")
            elif not str(self.STRIPE_SECRET_KEY).startswith(("sk_live_", "rk_live_")):
                warnings.append("STRIPE_SECRET_KEY is not a live key: payments are test payments.")
        if not self.PURGE_DELETED_FILES:
            warnings.append("PURGE_DELETED_FILES is false: files of deleted items and deleted organizations "
                            "stay in storage indefinitely, past the dates the product promises.")
        if not self.ENABLE_FILE_SCANNING:
            warnings.append("ENABLE_FILE_SCANNING is false: uploads are checked against their type but not scanned for malware.")
        if not self.ERROR_WEBHOOK_URL:
            warnings.append("ERROR_WEBHOOK_URL is not set: unhandled errors are only written to the log.")
        return warnings

    @validator("ALLOWED_MIME_TYPES", pre=True)
    def parse_mime_types(cls, v):
        if isinstance(v, str):
            return v
        return ",".join(v)


# Create settings instance
settings = Settings()
