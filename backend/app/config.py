from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    app_name: str = "armora-mini"
    app_host: str = "0.0.0.0"
    app_port: int = 8001

    graph_mode: str = "mock"  # "mock" | "http" | "arango"
    graph_api_base_url: str = "http://localhost:8000"
    graph_api_token: str = ""
    graph_api_timeout_seconds: int = 15

    arango_url: str = "http://127.0.0.1:8529"
    arango_db: str = "jdih"
    arango_username: str = "jdih_reader"
    arango_password: str = "170206"
    arango_timeout_seconds: int = 15

    llm_provider: str = "openai"
    llm_base_url: str = "https://router.yosaphatprs.dev/v1"
    llm_model: str = "ailab-internship"
    llm_api_key: str = "sk-c60b5b633b8ba408-fei6ir-6cff6afb"

    agent_max_tool_rounds: int = 3

settings = Settings()