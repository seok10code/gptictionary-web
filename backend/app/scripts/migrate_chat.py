"""Create the tables for GPTictionary AI Chat."""
from backend.app.db.database import engine
from backend.app.models.chat import ChatConversation, ChatTurn


if __name__ == "__main__":
    for model in (ChatConversation, ChatTurn):
        model.__table__.create(engine, checkfirst=True)
