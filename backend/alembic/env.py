"""Use the application's connection URL and all three model registries."""
from alembic import context
from sqlalchemy import create_engine, pool

from app import insight_models, ml_models  # noqa: F401
from app.config import DATABASE_URL
from app.models import Base

if context.is_offline_mode():
    context.configure(url=DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(DATABASE_URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=Base.metadata,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()
