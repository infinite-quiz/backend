"""Persist friend requests and friendships."""

import sqlalchemy as sa
from alembic import op

revision = "ee7302f9da4c"
down_revision = "3d507ef0751d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "friendships",
        sa.Column("first_user_id", sa.String(36), nullable=False),
        sa.Column("second_user_id", sa.String(36), nullable=False),
        sa.Column("requester_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["first_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["second_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("first_user_id", "second_user_id"),
        sa.CheckConstraint("first_user_id <> second_user_id", name="ck_friendships_distinct_users"),
        sa.CheckConstraint(
            "requester_id IN (first_user_id, second_user_id)",
            name="ck_friendships_requester_is_member",
        ),
    )
    op.create_index("ix_friendships_second_user_id", "friendships", ["second_user_id"])


def downgrade() -> None:
    op.drop_index("ix_friendships_second_user_id", table_name="friendships")
    op.drop_table("friendships")
