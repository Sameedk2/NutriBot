"""initial schema

Revision ID: af4eaddde86a
Revises:
Create Date: 2026-10-02 09:56:15.329170
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "af4eaddde86a"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("full_name", sa.String(length=200), nullable=True),
        sa.Column("profile_picture", sa.String(length=2048), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "email_tokens",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "purpose",
            sa.Enum(
                "verify_email",
                "reset_password",
                name="email_token_purpose",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('verify_email', 'reset_password')",
            name=op.f("ck_email_tokens_email_token_purpose"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_email_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_email_tokens_token_hash")),
    )
    op.create_index(
        "ix_email_tokens_user_id_purpose", "email_tokens", ["user_id", "purpose"], unique=False
    )
    op.create_table(
        "exercise_entries",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=False),
        sa.Column("sets", sa.Integer(), nullable=True),
        sa.Column("reps", sa.Integer(), nullable=True),
        sa.Column("weight_kg", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("calories_burned", sa.Numeric(precision=7, scale=1), nullable=True),
        sa.Column(
            "calories_source",
            sa.Enum(
                "user_entered",
                "estimated",
                name="calories_source",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=True,
        ),
        sa.Column("performed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "calories_source IN ('user_entered', 'estimated')",
            name=op.f("ck_exercise_entries_calories_source"),
        ),
        sa.CheckConstraint(
            "(calories_burned IS NULL) = (calories_source IS NULL)",
            name=op.f("ck_exercise_entries_calories_source_matches_value"),
        ),
        sa.CheckConstraint(
            "calories_burned IS NULL OR calories_burned BETWEEN 0 AND 20000",
            name=op.f("ck_exercise_entries_calories_range"),
        ),
        sa.CheckConstraint(
            "duration_min BETWEEN 1 AND 1440", name=op.f("ck_exercise_entries_duration_range")
        ),
        sa.CheckConstraint(
            "reps IS NULL OR reps BETWEEN 1 AND 10000", name=op.f("ck_exercise_entries_reps_range")
        ),
        sa.CheckConstraint(
            "sets IS NULL OR sets BETWEEN 1 AND 1000", name=op.f("ck_exercise_entries_sets_range")
        ),
        sa.CheckConstraint(
            "weight_kg IS NULL OR weight_kg BETWEEN 0 AND 1000",
            name=op.f("ck_exercise_entries_weight_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_exercise_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exercise_entries")),
    )
    op.create_index(
        "ix_exercise_entries_user_id_local_date",
        "exercise_entries",
        ["user_id", "local_date"],
        unique=False,
    )
    op.create_table(
        "foods",
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("brand", sa.String(length=255), nullable=True),
        sa.Column(
            "source",
            sa.Enum(
                "seed",
                "user",
                "import",
                name="food_source",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(length=100), nullable=True),
        sa.Column("serving_size", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("serving_unit", sa.String(length=20), nullable=False),
        sa.Column("grams_per_serving", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("calories", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("protein_g", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("carbohydrates_g", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("fat_g", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("fiber_g", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("sugar_g", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("sodium_mg", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('simple', coalesce(name, '') || ' ' || coalesce(brand, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source IN ('seed', 'user', 'import')", name=op.f("ck_foods_food_source")
        ),
        sa.CheckConstraint(
            "(fiber_g IS NULL OR fiber_g BETWEEN 0 AND 100) AND (sugar_g IS NULL OR sugar_g BETWEEN 0 AND 100) AND (sodium_mg IS NULL OR sodium_mg >= 0)",
            name=op.f("ck_foods_micros_range"),
        ),
        sa.CheckConstraint("calories BETWEEN 0 AND 1000", name=op.f("ck_foods_calories_range")),
        sa.CheckConstraint(
            "protein_g BETWEEN 0 AND 100 AND carbohydrates_g BETWEEN 0 AND 100 AND fat_g BETWEEN 0 AND 100",
            name=op.f("ck_foods_macros_range"),
        ),
        sa.CheckConstraint(
            "serving_size > 0 AND grams_per_serving > 0", name=op.f("ck_foods_serving_positive")
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_foods_owner_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_foods")),
        sa.UniqueConstraint("source", "external_id", name="uq_foods_source_external_id"),
    )
    op.create_index(
        "ix_foods_name_trgm",
        "foods",
        ["name"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index("ix_foods_owner_id", "foods", ["owner_id"], unique=False)
    op.create_index(
        "ix_foods_search_vector", "foods", ["search_vector"], unique=False, postgresql_using="gin"
    )
    op.create_table(
        "meals",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "meal_type",
            sa.Enum(
                "breakfast",
                "lunch",
                "dinner",
                "snack",
                name="meal_type",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("eaten_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "meal_type IN ('breakfast', 'lunch', 'dinner', 'snack')",
            name=op.f("ck_meals_meal_type"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_meals_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_meals")),
    )
    op.create_index("ix_meals_user_id_local_date", "meals", ["user_id", "local_date"], unique=False)
    op.create_table(
        "nutrition_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column(
            "sex",
            sa.Enum(
                "male",
                "female",
                "unspecified",
                name="sex",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("height_cm", sa.Numeric(precision=5, scale=1), nullable=False),
        sa.Column("weight_kg", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column(
            "activity_level",
            sa.Enum(
                "sedentary",
                "light",
                "moderate",
                "very_active",
                "athlete",
                name="activity_level",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "goal",
            sa.Enum(
                "fat_loss",
                "maintenance",
                "muscle_gain",
                name="goal",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("target_weight_kg", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("daily_calorie_target", sa.Integer(), nullable=True),
        sa.Column("daily_protein_target_g", sa.Numeric(precision=6, scale=1), nullable=True),
        sa.Column("daily_carbohydrate_target_g", sa.Numeric(precision=6, scale=1), nullable=True),
        sa.Column("daily_fat_target_g", sa.Numeric(precision=6, scale=1), nullable=True),
        sa.Column("water_target_ml", sa.Integer(), nullable=True),
        sa.Column(
            "target_source",
            sa.Enum(
                "calculated",
                "manual_override",
                name="target_source",
                native_enum=False,
                create_constraint=False,
            ),
            server_default="calculated",
            nullable=False,
        ),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "activity_level IN ('sedentary', 'light', 'moderate', 'very_active', 'athlete')",
            name=op.f("ck_nutrition_profiles_activity_level"),
        ),
        sa.CheckConstraint(
            "goal IN ('fat_loss', 'maintenance', 'muscle_gain')",
            name=op.f("ck_nutrition_profiles_goal"),
        ),
        sa.CheckConstraint(
            "sex IN ('male', 'female', 'unspecified')", name=op.f("ck_nutrition_profiles_sex")
        ),
        sa.CheckConstraint(
            "target_source IN ('calculated', 'manual_override')",
            name=op.f("ck_nutrition_profiles_target_source"),
        ),
        sa.CheckConstraint(
            "(daily_protein_target_g IS NULL OR daily_protein_target_g >= 0) AND (daily_carbohydrate_target_g IS NULL OR daily_carbohydrate_target_g >= 0) AND (daily_fat_target_g IS NULL OR daily_fat_target_g >= 0)",
            name=op.f("ck_nutrition_profiles_macro_targets_non_negative"),
        ),
        sa.CheckConstraint(
            "daily_calorie_target IS NULL OR daily_calorie_target BETWEEN 1 AND 20000",
            name=op.f("ck_nutrition_profiles_calorie_target_range"),
        ),
        sa.CheckConstraint(
            "height_cm BETWEEN 50 AND 272", name=op.f("ck_nutrition_profiles_height_plausible")
        ),
        sa.CheckConstraint(
            "target_weight_kg IS NULL OR target_weight_kg BETWEEN 20 AND 500",
            name=op.f("ck_nutrition_profiles_target_weight_plausible"),
        ),
        sa.CheckConstraint(
            "water_target_ml IS NULL OR water_target_ml BETWEEN 1 AND 20000",
            name=op.f("ck_nutrition_profiles_water_target_range"),
        ),
        sa.CheckConstraint(
            "weight_kg BETWEEN 20 AND 500", name=op.f("ck_nutrition_profiles_weight_plausible")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_nutrition_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nutrition_profiles")),
        sa.UniqueConstraint("user_id", name=op.f("uq_nutrition_profiles_user_id")),
    )
    op.create_table(
        "oauth_identities",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "provider",
            sa.Enum("google", name="oauth_provider", native_enum=False, create_constraint=False),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "provider IN ('google')", name=op.f("ck_oauth_identities_oauth_provider")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_oauth_identities_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_oauth_identities")),
        sa.UniqueConstraint("provider", "subject", name="uq_oauth_identities_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_oauth_identities_user_id_provider"),
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"], unique=False)
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_table(
        "water_entries",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("amount_ml", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "amount_ml BETWEEN 1 AND 10000", name=op.f("ck_water_entries_amount_range")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_water_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_water_entries")),
    )
    op.create_index(
        "ix_water_entries_user_id_local_date",
        "water_entries",
        ["user_id", "local_date"],
        unique=False,
    )
    op.create_table(
        "weight_entries",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("weight_kg", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "weight_kg BETWEEN 20 AND 500", name=op.f("ck_weight_entries_weight_plausible")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_weight_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_weight_entries")),
    )
    op.create_index(
        "ix_weight_entries_user_id_local_date",
        "weight_entries",
        ["user_id", "local_date"],
        unique=False,
    )
    op.create_index(
        "ix_weight_entries_user_id_recorded_at",
        "weight_entries",
        ["user_id", "recorded_at"],
        unique=False,
    )
    op.create_table(
        "meal_items",
        sa.Column("meal_id", sa.Uuid(), nullable=False),
        sa.Column("food_id", sa.Uuid(), nullable=False),
        sa.Column("food_name", sa.String(length=255), nullable=False),
        sa.Column("quantity_g", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("calories", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("protein_g", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("carbohydrates_g", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("fat_g", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column(
            "fiber_g", sa.Numeric(precision=7, scale=2), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "calories >= 0 AND protein_g >= 0 AND carbohydrates_g >= 0 AND fat_g >= 0 AND fiber_g >= 0",
            name=op.f("ck_meal_items_nutrients_non_negative"),
        ),
        sa.CheckConstraint(
            "quantity_g > 0 AND quantity_g <= 20000", name=op.f("ck_meal_items_quantity_range")
        ),
        sa.ForeignKeyConstraint(
            ["food_id"],
            ["foods.id"],
            name=op.f("fk_meal_items_food_id_foods"),
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.ForeignKeyConstraint(
            ["meal_id"], ["meals.id"], name=op.f("fk_meal_items_meal_id_meals"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_meal_items")),
    )
    op.create_index("ix_meal_items_food_id", "meal_items", ["food_id"], unique=False)
    op.create_index("ix_meal_items_meal_id", "meal_items", ["meal_id"], unique=False)


def downgrade() -> None:
    # pg_trgm is intentionally left installed: other objects/databases may rely on it.
    op.drop_index("ix_meal_items_meal_id", table_name="meal_items")
    op.drop_index("ix_meal_items_food_id", table_name="meal_items")
    op.drop_table("meal_items")
    op.drop_index("ix_weight_entries_user_id_recorded_at", table_name="weight_entries")
    op.drop_index("ix_weight_entries_user_id_local_date", table_name="weight_entries")
    op.drop_table("weight_entries")
    op.drop_index("ix_water_entries_user_id_local_date", table_name="water_entries")
    op.drop_table("water_entries")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_table("oauth_identities")
    op.drop_table("nutrition_profiles")
    op.drop_index("ix_meals_user_id_local_date", table_name="meals")
    op.drop_table("meals")
    op.drop_index("ix_foods_search_vector", table_name="foods", postgresql_using="gin")
    op.drop_index("ix_foods_owner_id", table_name="foods")
    op.drop_index(
        "ix_foods_name_trgm",
        table_name="foods",
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.drop_table("foods")
    op.drop_index("ix_exercise_entries_user_id_local_date", table_name="exercise_entries")
    op.drop_table("exercise_entries")
    op.drop_index("ix_email_tokens_user_id_purpose", table_name="email_tokens")
    op.drop_table("email_tokens")
    op.drop_table("users")
