"""Enumerations shared by models, schemas and services.

Stored as VARCHAR + CHECK constraint (not native PostgreSQL enums) so adding a value is a
simple constraint change in a migration rather than an ``ALTER TYPE`` dance.
"""

from enum import StrEnum


class AuthProvider(StrEnum):
    GOOGLE = "google"


class EmailTokenPurpose(StrEnum):
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"  # noqa: S105 - purpose label, not a credential


class Sex(StrEnum):
    MALE = "male"
    FEMALE = "female"
    UNSPECIFIED = "unspecified"


class ActivityLevel(StrEnum):
    SEDENTARY = "sedentary"
    LIGHT = "light"
    MODERATE = "moderate"
    VERY_ACTIVE = "very_active"
    ATHLETE = "athlete"


class Goal(StrEnum):
    FAT_LOSS = "fat_loss"
    MAINTENANCE = "maintenance"
    MUSCLE_GAIN = "muscle_gain"


class TargetSource(StrEnum):
    CALCULATED = "calculated"
    MANUAL_OVERRIDE = "manual_override"


class FoodSource(StrEnum):
    SEED = "seed"
    USER = "user"
    IMPORT = "import"


class MealType(StrEnum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class CaloriesSource(StrEnum):
    USER_ENTERED = "user_entered"
    ESTIMATED = "estimated"
