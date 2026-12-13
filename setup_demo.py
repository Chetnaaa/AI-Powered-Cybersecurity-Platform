from pathlib import Path
from secrets import token_hex

with Path(".env").open("x") as file:
    for key in [
        "JWT_SECRET",
        "DB_PASSWORD",
        "STORE_PASSWORD",
        "AMBER_ANALYST",
        "AMBER_REVIEWER",
        "BLUE_ANALYST",
        "BLUE_REVIEWER",
    ]:
        print(key + "=" + token_hex(24), file=file)
    print(Path(".env.example").read_text(), file=file)
Path(".env").chmod(0o600)
