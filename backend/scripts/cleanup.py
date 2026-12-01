#!/usr/bin/env python
"""
Cleanup script for InsightIQ.
Can be run via cron to perform periodic cleanup of old files and orphaned datasets.

Usage:
    python -m scripts.cleanup
    python -m scripts.cleanup --all
    python -m scripts.cleanup --old-uploads
    python -m scripts.cleanup --temp-files
    python -m scripts.cleanup --orphans
    python -m scripts.cleanup --r2-orphans

Environment variables:
    DATABASE_URL - PostgreSQL connection string (required for production)
    R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME - For R2 cleanup
"""

import argparse
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.cleanup.service import cleanup_service
import structlog

structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


def main():
    parser = argparse.ArgumentParser(description="InsightIQ Cleanup Script")
    parser.add_argument("--all", action="store_true", help="Run all cleanup tasks")
    parser.add_argument("--old-uploads", action="store_true", help="Clean old uploads")
    parser.add_argument("--temp-files", action="store_true", help="Clean temp files")
    parser.add_argument("--orphans", action="store_true", help="Clean orphaned datasets")
    parser.add_argument("--r2-orphans", action="store_true", help="Clean R2 orphans")
    parser.add_argument("--stats", action="store_true", help="Show storage stats only")

    args = parser.parse_args()

    if args.stats:
        stats = cleanup_service.get_storage_stats()
        print(f"Storage Stats: {stats}")
        return

    if args.all or not (args.old_uploads or args.temp_files or args.orphans or args.r2_orphans):
        logger.info("Running all cleanups")
        results = cleanup_service.run_all_cleanups()
        print(f"Cleanup Results: {results}")
    else:
        results = {}
        if args.old_uploads:
            results["old_uploads_cleaned"] = cleanup_service.cleanup_old_uploads()
        if args.temp_files:
            results["temp_files_cleaned"] = cleanup_service.cleanup_temp_files()
        if args.orphans:
            results["orphaned_datasets_cleaned"] = cleanup_service.cleanup_orphaned_datasets()
        if args.r2_orphans:
            results["r2_orphans_cleaned"] = cleanup_service.cleanup_r2_orphans()

        logger.info("cleanup_complete", **results)
        print(f"Cleanup Results: {results}")


if __name__ == "__main__":
    main()
