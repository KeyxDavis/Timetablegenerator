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
        choices=(
            "local",
            "vercel",
            "azure-netlify",
            "netlify-cloudflare",
            "cloudflare",
        ),
        default="local",
    )
    args = parser.parse_args()

    problems = []

    if args.target == "local":
        print("Local configuration: SQLite/local development mode")
    elif args.target == "cloudflare":
        print("Cloudflare Worker configuration check")
        wrangler_config = BASE_DIR / "cloudflare" / "wrangler.jsonc"
        worker_entrypoint = BASE_DIR / "cloudflare_worker.py"
        d1_migration = BASE_DIR / "cloudflare" / "migrations" / "0001_initial.sql"
        if not d1_migration.is_file():
            problems.append("Cloudflare D1 migration file is missing")
        if not wrangler_config.is_file():
            problems.append("Cloudflare Wrangler configuration is missing")
        elif "REPLACE_WITH_D1_DATABASE_ID" in wrangler_config.read_text(
            encoding="utf-8"
        ):
            problems.append(
                "Replace the D1 database ID placeholder in cloudflare/wrangler.jsonc"
            )
        if not worker_entrypoint.is_file():
            problems.append("Cloudflare Worker entrypoint is missing")
    elif args.target in ("vercel", "azure-netlify"):
        supabase_migration = (
            BASE_DIR
            / "supabase"
            / "migrations"
            / "20261116170000_timetable_app_schema.sql"
        )
        if not supabase_migration.is_file():
            problems.append("Supabase migration file is missing")
        print("Production configuration check")
        for name in REQUIRED_PRODUCTION_VARIABLES:
            if not os.environ.get(name, "").strip():
                problems.append(f"Missing environment variable: {name}")

        if os.environ.get("SESSION_COOKIE_SECURE", "").lower() != "true":
            problems.append("SESSION_COOKIE_SECURE must be true for HTTPS production")

    elif args.target == "netlify-cloudflare":
        print("Netlify frontend with Cloudflare D1 backend check")

    if args.target in ("azure-netlify", "netlify-cloudflare"):
        netlify_config = BASE_DIR / "netlify.toml"
        if "YOUR-API-HOST" in netlify_config.read_text(encoding="utf-8"):
            problems.append(
                "Replace YOUR-API-HOST in netlify.toml with your backend hostname"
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
