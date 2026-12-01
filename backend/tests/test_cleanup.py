import pytest
import time
from pathlib import Path
from app.services.cleanup.service import CleanupService
from app.core.database import init_db, get_db_session
from app.models.database import DatasetModel
import uuid


class TestCleanupService:
    @classmethod
    def setup_class(cls):
        init_db()

    def setup_method(self):
        self.service = CleanupService()

    def test_cleanup_old_uploads_preserves_db_linked_files(self):
        """Files linked to datasets in DB should not be deleted even if old."""
        # Create a dataset record in DB
        dataset_id = str(uuid.uuid4())
        with get_db_session() as db:
            ds = DatasetModel(
                id=dataset_id,
                name="Test Dataset",
                original_filename="test.csv",
                file_type="csv",
                file_size_bytes=100,
                row_count=10,
                column_count=2,
            )
            db.add(ds)
            db.commit()

        # Create an old file linked to this dataset
        old_file = self.service.upload_dir / f"{dataset_id}.csv"
        old_file.write_text("test,data\n1,2\n")
        # Set mtime to 8 days ago
        old_time = time.time() - (8 * 86400)
        import os
        os.utime(old_file, (old_time, old_time))

        # Create an old file NOT linked to any dataset
        orphan_file = self.service.upload_dir / f"orphan_{uuid.uuid4()}.csv"
        orphan_file.write_text("test,data\n1,2\n")
        os.utime(orphan_file, (old_time, old_time))

        # Run cleanup
        cleaned = self.service.cleanup_old_uploads()

        # Only the orphan file should be deleted
        assert cleaned == 1
        assert old_file.exists()
        assert not orphan_file.exists()

        # Cleanup
        with get_db_session() as db:
            db.query(DatasetModel).filter(DatasetModel.id == dataset_id).delete()
            db.commit()

    def test_cleanup_temp_files(self):
        """Temp files older than 1 hour should be deleted."""
        temp_file = self.service.upload_dir / f"tmp_{uuid.uuid4()}.csv"
        temp_file.write_text("test")
        old_time = time.time() - 7200  # 2 hours ago
        import os
        os.utime(temp_file, (old_time, old_time))

        # Create a recent temp file
        recent_temp = self.service.upload_dir / f"tmp_{uuid.uuid4()}.csv"
        recent_temp.write_text("test")

        cleaned = self.service.cleanup_temp_files()

        assert cleaned == 1
        assert not temp_file.exists()
        assert recent_temp.exists()

    def test_cleanup_orphaned_datasets(self):
        """Files without DB records should be deleted."""
        # Clean up any existing files first
        for f in self.service.upload_dir.glob("*"):
            if f.is_file():
                try:
                    f.unlink()
                except:
                    pass

        # Create an orphan file
        orphan_file = self.service.upload_dir / f"orphan_{uuid.uuid4()}.csv"
        orphan_file.write_text("test")

        # Create a file linked to a dataset
        dataset_id = str(uuid.uuid4())
        with get_db_session() as db:
            ds = DatasetModel(
                id=dataset_id,
                name="Test",
                original_filename="test.csv",
                file_type="csv",
                file_size_bytes=100,
                row_count=10,
                column_count=2,
            )
            db.add(ds)
            db.commit()

        linked_file = self.service.upload_dir / f"{dataset_id}.csv"
        linked_file.write_text("test")

        cleaned = self.service.cleanup_orphaned_datasets()

        assert cleaned == 1
        assert not orphan_file.exists()
        assert linked_file.exists()

        # Cleanup
        with get_db_session() as db:
            db.query(DatasetModel).filter(DatasetModel.id == dataset_id).delete()
            db.commit()

    def test_get_storage_stats(self):
        """Storage stats should return correct counts."""
        stats = self.service.get_storage_stats()
        assert "total_files" in stats
        assert "total_size_bytes" in stats
        assert "total_size_mb" in stats

    def test_run_all_cleanups(self):
        """run_all_cleanups should execute all cleanup tasks."""
        results = self.service.run_all_cleanups()
        assert "old_uploads_cleaned" in results
        assert "temp_files_cleaned" in results
        assert "orphaned_datasets_cleaned" in results
        assert "r2_orphans_cleaned" in results
        assert "storage_stats" in results


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
