
import os
import mysql.connector
import sqlparse

from pathlib import Path
from dotenv import load_dotenv

# Load database credentials from .env
load_dotenv(override=True)

# Find the project folder
BASE_DIR = Path(__file__).resolve().parent
SQL_FOLDER = BASE_DIR / "database"

# Database configuration
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD"),
    "port": int(os.getenv("DB_PORT", 3306))
}

DATABASE_NAME = os.getenv("DB_NAME", "campusfix")

# SQL files in dependency order
SQL_FILES = [
    "campusfix_users.sql",
    "campusfix_complaints.sql",
    "campusfix_complaint_evidence.sql",
    "campusfix_complaint_reports.sql",
    "campusfix_support_conversations.sql",
    "campusfix_support_messages.sql"
]


def setup_database():

    connection = None
    cursor = None

    try:
        print("\nCampusFix Database Setup")
        print("------------------------")

        # Connect to MySQL without selecting a database
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        print("Connected to MySQL successfully.")

        # Create database if it does not exist
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{DATABASE_NAME}`"
        )

        print("Database checked/created.")

        # Select CampusFix database
        cursor.execute(f"USE `{DATABASE_NAME}`")

        # Prevent accidental overwriting of existing tables
        cursor.execute("SHOW TABLES")
        existing_tables = cursor.fetchall()

        if existing_tables:
            print("\nCampusFix tables already exist.")
            print("Setup stopped to protect existing data.")
            return

        # Check that all SQL files exist before importing
        for filename in SQL_FILES:
            file_path = SQL_FOLDER / filename

            if not file_path.exists():
                print("\nMissing SQL file:", filename)
                print("Please check your database folder.")
                return

        # Temporarily disable foreign key checks
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")

        # Import each SQL file
        for filename in SQL_FILES:

            file_path = SQL_FOLDER / filename

            print("\nImporting:", filename)

            with open(file_path, "r", encoding="utf-8") as sql_file:
                sql_content = sql_file.read()

            statements = sqlparse.split(sql_content)

            for statement in statements:

                statement = statement.strip()

                if statement:
                    cursor.execute(statement)

            connection.commit()

            print("Successfully imported:", filename)

        # Re-enable foreign key checks
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

        connection.commit()

        print("\n------------------------")
        print("CampusFix database setup completed!")
        print("You can now run: python app.py")

    except mysql.connector.Error as error:

        print("\nMySQL Error:", error)

        if connection:
            connection.rollback()

    except Exception as error:

        print("\nSetup Error:", error)

        if connection:
            connection.rollback()

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


if __name__ == "__main__":
    setup_database()
