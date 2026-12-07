import psycopg2
import os
from sqlalchemy.engine import make_url

SQLALCHEMY_DATABASE_URI = os.environ.get("SQLALCHEMY_DATABASE_URI")


def can_we_connect_to_postgres():
    try:
        connection = psycopg2.connect(SQLALCHEMY_DATABASE_URI)
        connection.close()
        return True
    except Exception as e:
        print(f"[ERROR] {e}".strip())
        return False


# never write the password to the log
print(
    "[INFO] Checking if we can connect to the database server: "
    f"{make_url(SQLALCHEMY_DATABASE_URI).render_as_string(hide_password=True)}"
)
if not can_we_connect_to_postgres():
    print(f"[ERROR] Unable to connect to the database server")
    exit(1)
print(f"[INFO] Successfully connected to the database server")
exit(0)
