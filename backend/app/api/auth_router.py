import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr

from app.database import get_db
from app.models.schemas import User, APIKey
from app.services.auth import hash_password, verify_password, create_access_token, generate_api_key
from app.dependencies import get_current_user

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str = ""

class APIKeyCreate(BaseModel):
    name: str

@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
def register_user(user_in: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == user_in.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
        
    user_id = str(uuid.uuid4())
    hashed = hash_password(user_in.password)
    
    new_user = User(
        id=user_id,
        email=user_in.email,
        hashed_password=hashed,
        role="admin" if user_in.email.endswith("@admin.com") else "analyst"
    )
    db.add(new_user)
    db.commit()
    
    return {"user_id": user_id, "email": user_in.email}

@auth_router.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
        
    access_token = create_access_token(user_id=user.id, role=user.role)
    return {"access_token": access_token, "token_type": "bearer"}

@auth_router.get("/me")
def read_users_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "is_active": current_user.is_active
    }

@auth_router.post("/api-keys")
def create_api_key(key_in: APIKeyCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    raw_key, key_hash = generate_api_key()
    
    db_key = APIKey(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        name=key_in.name,
        key_hash=key_hash
    )
    db.add(db_key)
    db.commit()
    
    return {
        "name": key_in.name,
        "api_key": raw_key,
        "warning": "Store securely. This key will not be shown again."
    }
