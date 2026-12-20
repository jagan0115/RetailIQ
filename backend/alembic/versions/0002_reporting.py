"""Add portable reporting views over the relational tables."""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    for statement in sql.split(";"):
        if statement.strip():
            op.execute(statement.strip())


def downgrade() -> None:
    op.execute("DROP VIEW v_monthly_cohorts")
    op.execute("DROP VIEW v_product_performance")
    op.execute("DROP VIEW v_daily_sales")
    op.execute("DROP VIEW v_retail_lines")
