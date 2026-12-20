import argparse
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
REQUIRED_PRODUCTION_VARIABLES = (
    "DATABASE_URL",
    "SECRET_KEY",
    "BUILDER_ADMIN_EMAIL",
    "BUILDER_ADMIN_PASSWORD",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check app deployment configuration.")
    parser.add_argument(
        "--target",
        choices=("local", "vercel", "azure-netlify", "cloudflare"),
        default="local",
    )
    args = parser.parse_args()

    problems = []

    migration = BASE_DIR / "supabase" / "migrations" / "20261116170000_timetable_app_schema.sql"
    if not migration.is_file():
        problems.append("Supabase migration file is missing")

    if args.target == "local":
        print("Local configuration: SQLite/local development mode")
    elif args.target == "cloudflare":
        print("Cloudflare Worker configuration check")
        wrangler_config = BASE_DIR / "cloudflare" / "wrangler.jsonc"
        worker_entrypoint = BASE_DIR / "cloudflare_worker.py"
        if not wrangler_config.is_file():
            problems.append("Cloudflare Wrangler configuration is missing")
        elif '"id": "00000000000000000000000000000000"' in wrangler_config.read_text(
            encoding="utf-8"
        ):
            problems.append("Replace the Hyperdrive ID placeholder in cloudflare/wrangler.jsonc")
        if not worker_entrypoint.is_file():
            problems.append("Cloudflare Worker entrypoint is missing")
    else:
        print("Production configuration check")
        for name in REQUIRED_PRODUCTION_VARIABLES:
            if not os.environ.get(name, "").strip():
                problems.append(f"Missing environment variable: {name}")

        if os.environ.get("SESSION_COOKIE_SECURE", "").lower() != "true":
            problems.append("SESSION_COOKIE_SECURE must be true for HTTPS production")

    if args.target == "azure-netlify":
        netlify_config = BASE_DIR / "netlify.toml"
        if "YOUR-API-HOST" in netlify_config.read_text(encoding="utf-8"):
            problems.append(
                "Replace YOUR-API-HOST in netlify.toml with your Azure or Cloudflare backend hostname"
            )

    if problems:
        print("Deployment configuration needs attention:")
        for problem in problems:
            print(f"- {problem}")
        return 1

    print("Required deployment configuration is present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
