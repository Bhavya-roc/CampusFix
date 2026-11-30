import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv(override=True)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME", "campusfix"),
    "port": int(os.getenv("DB_PORT", 3306))
}
print("DB USER:", DB_CONFIG["user"])
print("DB PASSWORD LOADED:", bool(DB_CONFIG["password"]))
print("DB PASSWORD LENGTH:", len(DB_CONFIG["password"] or ""))

def connect_db():
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        return connection

    except mysql.connector.Error as error:
        print("Database connection error:", error)
        return None
