from motor.motor_asyncio import AsyncIOMotorClient


def create_database(uri: str):
    return AsyncIOMotorClient(uri).fixture
