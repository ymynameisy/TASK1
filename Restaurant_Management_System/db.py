"""The only file that talks to MySQL directly.

Each helper does what you do by hand in Workbench:
connect -> run a query -> read the result -> disconnect.
"""

import mysql.connector

from config import DB_CONFIG


def get_connection():
    return mysql.connector.connect(**DB_CONFIG)


def fetch_all(sql, params=()):
    """Run a SELECT and return every row as a list of dictionaries."""
    connection = get_connection()
    try:
        # dictionary=True gives row["ITEM_NAME"] instead of row[1]
        cursor = connection.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        connection.close()


def fetch_one(sql, params=()):
    """Run a SELECT and return the first row, or None if nothing matched."""
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    """Run an INSERT, UPDATE or DELETE. Returns how many rows changed."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(sql, params)
        connection.commit()  # without this line, MySQL throws the change away
        return cursor.rowcount
    finally:
        connection.close()
