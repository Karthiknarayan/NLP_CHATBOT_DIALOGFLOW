from pydantic_settings import BaseSettings, SettingsConfigDict

class MainSettings(BaseSettings):
    host: str
    user: str  # Change to your postgres username
    password: str # Change to your postgres password
    dbname: str
    port: int = 5432
    sslmode: str = "prefer"
    bill_storage_path: str
    public_base_url: str | None = None
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', case_sensitive=True, extra='ignore')
