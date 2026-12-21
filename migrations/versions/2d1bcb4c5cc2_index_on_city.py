"""index on city

Revision ID: 2d1bcb4c5cc2
Revises: 3347ff4bb09a
Create Date: 2026-12-21 12:35:37.778099

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2d1bcb4c5cc2"
down_revision: str | Sequence[str] | None = "3347ff4bb09a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_listings_city", "listings", ["city"])


def downgrade() -> None:
    op.drop_index("ix_listings_city", table_name="listings")
