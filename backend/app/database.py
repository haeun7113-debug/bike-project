from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event
class Settings(BaseSettings):
    data_source: str = 'csv'
    db_url: str = ''
    cookie_secure: bool = False
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
settings = Settings()
@lru_cache(maxsize=1)
def get_engine():
    engine = create_engine(settings.db_url, pool_pre_ping=True)
    @event.listens_for(engine, 'connect')
    def timezone(conn, record):
        with conn.cursor() as cursor:
            cursor.execute("SET time_zone = '+09:00'")
    return engine
