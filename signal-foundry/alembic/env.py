from alembic import context
from app import models  # noqa: F401
from app.config import get_settings
from app.database import Base, make_engine

target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(
        url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with make_engine(get_settings().database_url).connect() as connection:
        # SQLite batch table copies need foreign keys off on this migration connection only.
        # PostgreSQL uses transactional ALTER TABLE and retains enforcement throughout.
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()
        if sqlite:
            if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("Migration left invalid foreign keys")
            connection.commit()
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
