from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings


client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)
db = client[settings.mongodb_db]

