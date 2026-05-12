from __future__ import annotations

from .database import init_schema


def main() -> None:
    init_schema()
    print("Database schema is ready.")


if __name__ == "__main__":
    main()
