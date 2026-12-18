import getpass
from werkzeug.security import generate_password_hash

email = input("Admin email: ").strip()
password = getpass.getpass("Admin password (minimum 10 characters): ")
if len(password) < 10:
    raise SystemExit("Password must contain at least 10 characters.")
print("\nAdd these lines to your .env file:\n")
print("ADMIN_EMAIL=" + email)
print("ADMIN_PASSWORD_HASH=" + generate_password_hash(password))
