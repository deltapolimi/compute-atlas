import argparse
import logging
import sys
import time

from compute_atlas.config import get_settings
from compute_atlas.db import get_engine
from compute_atlas.etl import engine as etl_engine
from compute_atlas.etl.loaders import LOADERS
from compute_atlas.exports import write_exports

log = logging.getLogger("compute_atlas.etl")


def run_once(keys: list[str] | None, export: bool) -> None:
    settings = get_settings()
    db = get_engine()
    etl_engine.run(db, settings, keys)
    if export:
        files = write_exports(db, settings.export_dir)
        log.info("wrote %d export files to %s", len(files), settings.export_dir)


def geocode(keys: list[str] | None) -> None:
    """Fill the geocoding cache without touching the database."""
    settings = get_settings().model_copy(update={"geocode_online": True})
    ctx = etl_engine.build_context(get_engine(), settings)
    try:
        for key in keys or list(LOADERS):
            count = sum(1 for _ in LOADERS[key]().extract(ctx))
            log.info("%s: geocoded %d records", key, count)
    finally:
        ctx.geocoder.save()


def schedule(keys: list[str] | None, export: bool) -> None:
    interval = get_settings().etl_interval_hours * 3600
    while True:
        try:
            run_once(keys, export)
        except Exception:
            log.exception("ETL run failed, retrying at the next interval")
        log.info("next run in %.1f hours", interval / 3600)
        time.sleep(interval)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas-etl", description="Compute Atlas ETL")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("run", "run the ETL once"),
        ("schedule", "run the ETL now and then every CA_ETL_INTERVAL_HOURS"),
        ("geocode", "fill data/geocode_cache.csv (online, about 1 request per second)"),
    ):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--only", action="append", choices=list(LOADERS), help="loader key")
        if name != "geocode":
            command.add_argument("--no-export", action="store_true", help="skip writing exports")
    sub.add_parser("export", help="write the export files from the current database")
    sub.add_parser("loaders", help="list loaders")

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    if args.command == "loaders":
        for key, loader in LOADERS.items():
            print(f"{key}\t{loader.description}")
    elif args.command == "run":
        run_once(args.only, not args.no_export)
    elif args.command == "schedule":
        schedule(args.only, not args.no_export)
    elif args.command == "geocode":
        geocode(args.only)
    elif args.command == "export":
        settings = get_settings()
        write_exports(get_engine(), settings.export_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
