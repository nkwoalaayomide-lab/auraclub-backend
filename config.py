import os
from functools import lru_cache

class Settings:
    app_name: str = os.getenv("APP_NAME", "Auraclub API")
    environment: str = os.getenv("ENVIRONMENT", "development")
    secret_key: str = os.getenv("SECRET_KEY", "CHANGE-ME-BEFORE-DEPLOYING")
    access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "10080"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./auraclub.db")
    cors_origins: list[str] = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
    r2_account_id: str = os.getenv("R2_ACCOUNT_ID", "")
    r2_access_key_id: str = os.getenv("R2_ACCESS_KEY_ID", "")
    r2_secret_access_key: str = os.getenv("R2_SECRET_ACCESS_KEY", "")
    r2_bucket_name: str = os.getenv("R2_BUCKET_NAME", "")
    r2_endpoint_url: str = os.getenv("R2_ENDPOINT_URL", "")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "100"))
    heartbeat_seconds: int = 5
    online_timeout_seconds: int = 15

    @property
    def r2_ready(self):
        return all([self.r2_access_key_id, self.r2_secret_access_key,
                    self.r2_bucket_name, self.r2_endpoint_url])

@lru_cache
def get_settings():
    return Settings()

settings = get_settings()
