"""User-related Pydantic schemas."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserGoalsSchema(BaseModel):
    """User nutrition goals schema."""
    calories: int = Field(default=2000, ge=1000, le=10000)
    protein: int = Field(default=150, ge=0, le=500)
    carbs: int = Field(default=250, ge=0, le=1000)
    fat: int = Field(default=65, ge=0, le=300)
    water_ml: int = Field(default=2500, ge=500, le=10000)


class UserCreateSchema(BaseModel):
    """Schema for user registration."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    first_name: Optional[str] = Field(default=None, max_length=100)
    last_name: Optional[str] = Field(default=None, max_length=100)
    
    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """Ensure password has at least one uppercase, one lowercase, and one digit."""
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLoginSchema(BaseModel):
    """Schema for user login."""
    email: EmailStr
    password: str


class UserResponseSchema(BaseModel):
    """Schema for user response (excludes sensitive data)."""
    id: int
    email: EmailStr
    first_name: Optional[str]
    last_name: Optional[str]
    goals: UserGoalsSchema
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class TokenResponseSchema(BaseModel):
    """Schema for JWT token response."""
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserResponseSchema


class PasswordChangeSchema(BaseModel):
    """Schema for password change."""
    current_password: str
    new_password: str = Field(min_length=8, max_length=100)
    
    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        """Ensure password has at least one uppercase, one lowercase, and one digit."""
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v
