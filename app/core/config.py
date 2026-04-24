from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from typing import Optional
import os

class Settings(BaseSettings):
    # Database
    DATABASE_URL: str
    
    # Application
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    SECRET_KEY: str = ""
    DEBUG: bool = True
    LOG_LEVEL: str = "info"
    FAST_STARTUP: bool = False  # Set to True to optimize for faster startup
    PRELOAD_MODELS: bool = True  # Set to False to skip model preloading
    LOG_DIR: str = "logs"
    LOG_FILE: str = "backend.log"
    LOG_MAX_BYTES: int = 5 * 1024 * 1024  # 5MB per file
    LOG_BACKUP_COUNT: int = 5
    LOG_CONSOLE: bool = False  # Write logs only to file by default
    
    # LLM Configuration
    LLM_PROVIDER: str = "groq"  # Options: groq, openai, claude, gemini, bedrock, multi_agent
    
    # Multi-Agent Configuration
    # When LLM_PROVIDER = "multi_agent", different agents can use different providers
    MULTI_AGENT_BASE_PROVIDER: str = "groq"  # Fallback provider for agents without specific provider
    
    # API Keys for different providers
    GROQ_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    CLAUDE_API_KEY: Optional[str] = None  # Anthropic API key
    GEMINI_API_KEY: Optional[str] = None  # Google AI API key
    
    # AWS Bedrock Configuration
    # AWS credentials can be provided via environment variables or IAM role
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: Optional[str] = None  # e.g., "us-east-1", "us-west-2"
    
    # Provider-specific model configurations
    GROQ_MODEL: str = "llama-3.1-8b-instant"
    OPENAI_MODEL: str = "gpt-4o-mini"
    CLAUDE_MODEL: str = "claude-3-5-sonnet-20241022"
    GEMINI_MODEL: str = "gemini-1.5-flash"
    BEDROCK_MODEL: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"  # AWS Bedrock model ID
    
    LLM_TIMEOUT: int = 30  # Timeout in seconds for LLM API calls
    
    # Proxy Configuration (for corporate networks)
    HTTP_PROXY: Optional[str] = None
    HTTPS_PROXY: Optional[str] = None
    NO_PROXY: Optional[str] = None
    
    # SSL/Certificate Configuration (for corporate networks)
    SSL_CERT_FILE: Optional[str] = None  # Path to custom certificate bundle
    REQUESTS_CA_BUNDLE: Optional[str] = None  # Alternative certificate bundle path
    SSL_VERIFY: str = "true"  # Set to "false" to disable SSL verification (not recommended)
    
    # Browser Configuration
    BROWSER_TIMEOUT: int = 30000
    SCREENSHOT_QUALITY: int = 80
    HEADLESS: bool = True
    
    # File Storage
    UPLOAD_DIR: str = "uploads"
    MAX_FILE_SIZE: int = 10 * 1024 * 1024  # 10MB
    
    # Root Cause Analysis Configuration
    AUTO_RCA_ENABLED: bool = True  # Enable automatic RCA for failed tests
    AUTO_RCA_MIN_FAILED_STEPS: int = 1  # Minimum failed steps to trigger auto-RCA

    # CORS — comma-separated browser origins allowed to call this API (cookies + cross-origin).
    # If unset, defaults to local Vite dev URLs. Set when the SPA is hosted on another origin.
    CORS_ORIGINS: Optional[str] = None
    
    model_config = ConfigDict(
        # Single-repo layout: only `.env` next to the backend app (cwd is typically `backend/`).
        # OS / Docker / CI environment variables still override file values as usual.
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow"  # Allow extra fields from .env (e.g., agent-specific LLM providers)
    )

# Global settings instance
settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.LOG_DIR, exist_ok=True)
