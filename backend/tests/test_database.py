import pytest
from sqlalchemy import inspect
from app.core.database import engine, get_db_session, init_db
from app.models.database import Base, DatasetModel, UserModel
from app.services.ingestion.service import IngestionService
import pandas as pd


class TestDatabaseModels:
    @classmethod
    def setup_class(cls):
        init_db()

    def test_dataset_model_has_user_id_column(self):
        inspector = inspect(engine)
        columns = [col['name'] for col in inspector.get_columns('datasets')]
        assert 'user_id' in columns

    def test_dataset_model_user_id_is_nullable(self):
        inspector = inspect(engine)
        columns = {col['name']: col for col in inspector.get_columns('datasets')}
        user_id_col = columns['user_id']
        assert user_id_col['nullable'] is True

    def test_dataset_model_user_id_foreign_key_exists(self):
        inspector = inspect(engine)
        fks = inspector.get_foreign_keys('datasets')
        user_id_fk = [fk for fk in fks if fk['constrained_columns'] == ['user_id']]
        assert len(user_id_fk) == 1
        assert user_id_fk[0]['referred_table'] == 'users'
        assert user_id_fk[0]['referred_columns'] == ['id']

    def test_user_model_has_datasets_relationship(self):
        assert hasattr(UserModel, 'datasets')
        assert UserModel.datasets.property.mapper.class_ == DatasetModel

    def test_dataset_model_has_owner_relationship(self):
        assert hasattr(DatasetModel, 'owner')
        assert DatasetModel.owner.property.mapper.class_ == UserModel


class TestDatabaseMigrations:
    def test_migration_files_exist(self):
        import os
        versions_dir = "backend/alembic/versions"
        files = os.listdir(versions_dir)
        py_files = [f for f in files if f.endswith('.py') and not f.startswith('__')]
        assert len(py_files) >= 2

    def test_initial_migration_exists(self):
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        import os

        config = Config("backend/alembic.ini")
        config.set_main_option("script_location", os.path.abspath("backend/alembic"))
        script = ScriptDirectory.from_config(config)
        revisions = list(script.walk_revisions())
        assert len(revisions) >= 2

    def test_new_migration_has_correct_revision(self):
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        import os

        config = Config("backend/alembic.ini")
        config.set_main_option("script_location", os.path.abspath("backend/alembic"))
        script = ScriptDirectory.from_config(config)
        head = script.get_current_head()
        assert head == 'db0fc8b2e53e'

    def test_new_migration_has_correct_down_revision(self):
        import os
        migration_file = "backend/alembic/versions/faa38b9edb10_add_user_id_to_datasets.py"
        assert os.path.exists(migration_file)
        with open(migration_file) as f:
            content = f.read()
        assert 'down_revision' in content
        assert '8e704e721fad' in content


class TestIngestionServiceOwnership:
    @classmethod
    def setup_class(cls):
        init_db()

    def setup_method(self):
        self.service = IngestionService()

    def test_create_metadata_includes_user_id(self):
        df = pd.DataFrame({"col1": [1, 2, 3], "col2": ["a", "b", "c"]})
        metadata = self.service.create_metadata(
            df, "test.csv", "csv", 100, "test-id", user_id="user-123"
        )
        assert metadata.user_id == "user-123"

    def test_create_metadata_user_id_optional(self):
        df = pd.DataFrame({"col1": [1, 2, 3]})
        metadata = self.service.create_metadata(
            df, "test.csv", "csv", 100, "test-id"
        )
        assert metadata.user_id is None

    def test_save_metadata_persists_user_id(self):
        df = pd.DataFrame({"col1": [1, 2, 3]})
        metadata = self.service.create_metadata(
            df, "test.csv", "csv", 100, "test-save-id", user_id="user-456"
        )
        self.service.save_metadata(metadata, "/tmp/test.csv")

        with get_db_session() as db:
            saved = db.query(DatasetModel).filter(DatasetModel.id == "test-save-id").first()
            assert saved is not None
            assert saved.user_id == "user-456"

        # Cleanup
        with get_db_session() as db:
            db.query(DatasetModel).filter(DatasetModel.id == "test-save-id").delete()
            db.commit()

    def test_model_to_metadata_includes_user_id(self):
        df = pd.DataFrame({"col1": [1, 2, 3]})
        metadata = self.service.create_metadata(
            df, "test.csv", "csv", 100, "test-model-id", user_id="user-789"
        )
        self.service.save_metadata(metadata, "/tmp/test.csv")

        with get_db_session() as db:
            model = db.query(DatasetModel).filter(DatasetModel.id == "test-model-id").first()
            converted = self.service._model_to_metadata(model)
            assert converted.user_id == "user-789"

        # Cleanup
        with get_db_session() as db:
            db.query(DatasetModel).filter(DatasetModel.id == "test-model-id").delete()
            db.commit()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])