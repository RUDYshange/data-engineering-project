import json
import os
from pathlib import Path

def get_sftp_password():

    password = os.environ.get("SFTP_PASSWORD")

    if password:
        return password

    env_file = Path(".env")

    if not env_file.exists():
        raise FileNotFoundError("Missing .env file. Create it using .env.example")

    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if line.startswith("SFTP_PASSWORD"):
            password = line.split("=", 1)[1].strip().strip("'").strip('"')

            if len(password) >= 2 and password[0] == password[-1] \
                and password[0] in ("'", '"'):

                password = password[1:-1]

            if password:
                return password

    raise ValueError("SFTP_PASSWORD is missing or empty.")

def generate_config():

    password = get_sftp_password()

    config = {
        "Global": {
            "Chroot": {
                "Directory": "%h",
                "StartPath": "sftp"
            }, 
            "Directories": ["sftp"]
        },
        "Users": [
            {
                "Username": "cdr_data",
                "Password": password
            }
        ]

    }

    output_file = Path("volumes/config/sftp/config.json")
    output_file.parent.mkdir(parents=True, exist_ok=True)

    output_file.write_text(json.dumps(config, indent=4), encoding="utf-8")

    print("SFTP configuration generated successfully.")


if __name__ == "__main__":
    generate_config()