from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app


async def _memory_storage():
    return memory_db.collection("users"), "memory"


async def _memory_collection(name: str):
    return memory_db.collection(name), "memory"


user_store.get_storage = _memory_storage
user_store.get_collection = _memory_collection
