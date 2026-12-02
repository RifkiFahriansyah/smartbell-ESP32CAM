import argparse
import getpass
import os

from app import create_app
from app.services.auth_service import create_or_update_admin

app = create_app()


def main():
    parser = argparse.ArgumentParser(description="Smartbell IoT Web Server & CLI")
    subparsers = parser.add_subparsers(dest="command")

    admin_parser = subparsers.add_parser(
        "create-admin", help="Membuat atau memperbarui akun administrator"
    )
    admin_parser.add_argument("--username", help="Username administrator")
    admin_parser.add_argument("--password", help="Password administrator (min. 6 karakter)")

    args = parser.parse_args()

    if args.command == "create-admin":
        username = args.username or input("Username admin: ").strip()
        password = args.password or getpass.getpass("Password admin (min. 6 karakter): ")
        with app.app_context():
            result = create_or_update_admin(username, password)
        print(f"Akun administrator '{result['username']}' berhasil ({result['action']}).")
        return

    host = os.environ.get("FLASK_HOST", "0.0.0.0")
    port = int(os.environ.get("FLASK_PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    main()
