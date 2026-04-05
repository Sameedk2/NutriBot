"""User model with SQLAlchemy 2.0 style type hints."""
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import String, DateTime, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db

if TYPE_CHECKING:
    from app.models.nutrition_log import NutritionLog
    from app.models.chat_history import ChatHistory


class User(db.Model):
    """User account with nutrition goals and preferences."""
    
    __tablename__ = "users"
    
    # Primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    
    # Authentication
    email: Mapped[str] = mapped_column(
        String(255), 
        unique=True, 
        index=True,
        nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    
    # Profile
    first_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Goals stored as JSON for flexibility
    goals_json: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        default='{"calories": 2000, "protein": 150, "carbs": 250, "fat": 65, "water_ml": 2500}'
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
    
    # Relationships with cascade delete
    nutrition_logs: Mapped[List["NutritionLog"]] = relationship(
        "NutritionLog",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="dynamic"
    )
    
    chat_history: Mapped[List["ChatHistory"]] = relationship(
        "ChatHistory",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="dynamic"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index('ix_users_email_created', 'email', 'created_at'),
    )
    
    def set_password(self, password: str) -> None:
        """Hash and set user password."""
        self.hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
    
    def check_password(self, password: str) -> bool:
        """Verify password against hash."""
        return check_password_hash(self.hashed_password, password)
    
    def get_goals(self) -> dict:
        """Parse goals JSON to dictionary."""
        import json
        try:
            return json.loads(self.goals_json or '{}')
        except json.JSONDecodeError:
            return {
                "calories": 2000,
                "protein": 150,
                "carbs": 250,
                "fat": 65,
                "water_ml": 2500
            }
    
    def set_goals(self, goals: dict) -> None:
        """Serialize goals dictionary to JSON."""
        import json
        self.goals_json = json.dumps(goals)
    
    def to_dict(self) -> dict:
        """Serialize user to dictionary (excludes sensitive data)."""
        return {
            "id": self.id,
            "email": self.email,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "goals": self.get_goals(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email})>"
