from alembic import context

from family_hub.db import Base, engine
from family_hub import models  # Registers the mapped tables.

def include_name(name, type_, parent_names):
    return type_ != "table" or not (name == "knowledge_fts" or name.startswith("knowledge_fts_"))


if context.is_offline_mode():
    context.configure(url=str(engine.url), target_metadata=Base.metadata, include_name=include_name, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, include_name=include_name)
        with context.begin_transaction():
            context.run_migrations()
