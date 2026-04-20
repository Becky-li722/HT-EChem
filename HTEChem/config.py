import os
from urllib.parse import quote_plus


DB_CONFIG = {
    "host": os.getenv("DASH_DB_HOST", "localhost"),
    "port": int(os.getenv("DASH_DB_PORT", "3306")),
    "user": os.getenv("DASH_DB_USER", "reviewer"),
    "password": os.getenv("DASH_DB_PASSWORD", ""),
    "database": os.getenv("DASH_DB_NAME", "electrochem"),
}


def get_database_url():
    password = quote_plus(DB_CONFIG["password"])
    return (
        "mysql+pymysql://"
        f"{DB_CONFIG['user']}:{password}"
        f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
    )
