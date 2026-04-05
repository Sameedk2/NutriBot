"""Chat history model for storing AI conversations."""
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import String, DateTime, Text, ForeignKey, Index, func, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

if TYPE_CHECKING:
    from app.models.user import User


class ChatHistory(db.Model):
    """Store AI chat conversations for context and history."""
    
    __tablename__ = "chat_history"
    
    # Primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    
    # Foreign key to user
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Message content
    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )  # 'user', 'assistant', 'system'
    
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )
    
    # Structured data extracted from AI response (JSON)
    structured_data: Mapped[Optional[str]] = mapped_column(
        String(2000),
        nullable=True
    )
    
    # Intent classification
    intent: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True
    )  # 'log_food', 'log_water', 'log_exercise', 'query_stats', 'general'
    
    # Token usage (if available from Ollama)
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Session ID for grouping conversations
    session_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="chat_history")
    
    # Indexes for performance
    __table_args__ = (
        Index('ix_chat_history_user_created', 'user_id', 'created_at'),
        Index('ix_chat_history_session', 'session_id', 'created_at'),
    )
    
    def to_dict(self) -> dict:
        """Serialize chat message to dictionary."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "role": self.role,
            "content": self.content,
            "structured_data": self.structured_data,
            "intent": self.intent,
            "session_id": self.session_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
    
    def __repr__(self) -> str:
        return f"<ChatHistory(id={self.id}, role={self.role}, intent={self.intent})>"
