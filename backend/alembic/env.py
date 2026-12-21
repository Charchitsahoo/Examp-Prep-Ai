from alembic import context
from app import models  # noqa: F401  (registers the tables)
from app.db import Base, get_engine

with get_engine().connect() as connection:
    if connection.dialect.name == "sqlite":
        # Batch migrations recreate tables; with foreign keys on, that would cascade-delete rows.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
