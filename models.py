from sqlalchemy import Column, Integer, String, Text
from database import Base


class ConversationHistory(Base):

    __tablename__ = "conversation_history"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(String(100), nullable=False, default="default")

    question = Column(Text, nullable=False)

    answer = Column(Text, nullable=False)