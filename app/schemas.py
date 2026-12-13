from pydantic import BaseModel, ConfigDict
from fastapi_users import schemas
import uuid

class PostCreate(BaseModel):
    title: str
    content: str 

class PostRead(PostCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)

class UserCreate(schemas.BaseUserCreate):
    pass

class UserRead(schemas.BaseUser[uuid.UUID]):
    pass

class UserUpdate(schemas.BaseUserUpdate):
    pass