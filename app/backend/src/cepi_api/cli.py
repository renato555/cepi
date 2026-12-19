"""`uv run cepi <command>`: backend commands run by hand in `app/backend`.

uv run cepi import-recipes <folder> --owner <email>
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from cepi_api import db
from cepi_api.config import get_settings
from cepi_api.recipe_import import OwnerNotFound, import_recipes


def _import_recipes(folder: Path, owner: str) -> int:
    database = make_url(get_settings().database_url).database
    print(f"Importing recipes from {folder} for {owner} (database {database})")
    try:
        with Session(db.get_engine()) as session:
            result = import_recipes(session, folder, owner)
    except (OwnerNotFound, NotADirectoryError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    for label, slugs in (
        ("created", result.created),
        ("updated", result.updated),
        ("unchanged", result.unchanged),
    ):
        for slug in slugs:
            print(f"  {label:<10} {slug}")
    for name, reason in result.skipped:
        print(f"  {'skipped':<10} {name}: {reason}")
    print(
        f"Created {len(result.created)}, updated {len(result.updated)}, "
        f"unchanged {len(result.unchanged)}, skipped {len(result.skipped)}."
    )
    return 1 if result.skipped else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cepi", description="CEPI backend commands.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    importer = commands.add_parser(
        "import-recipes",
        help="import recipe folders into the database for a user",
        description=(
            "Import every <folder>/<slug>/recipe.json (and image.jpg/.png/.webp) for the user "
            "with this email, who must have signed in once. Existing recipes with the same slug "
            "are updated, so running it again is safe. Invalid recipes are reported and skipped "
            "(exit code 1)."
        ),
    )
    importer.add_argument("folder", type=Path, help="folder holding one subfolder per recipe")
    importer.add_argument("--owner", required=True, metavar="EMAIL", help="the owner's email")

    args = parser.parse_args(argv)
    if args.command == "import-recipes":
        return _import_recipes(args.folder, args.owner)
    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
