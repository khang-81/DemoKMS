# secure_chat_api_mysql.py
import base64
from datetime import datetime, timezone
from typing import List

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from apscheduler.schedulers.background import BackgroundScheduler

from sqlalchemy import (
    Column, Integer, String, DateTime, Text, ForeignKey, create_engine, func
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker, Session

# cryptography
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization

import os

# -----------------------------
# Configuration (ENV or default)
# -----------------------------
DATABASE_URL = "mysql+pymysql://root:@127.0.0.1:3306/secure_chat?charset=utf8mb4"

SYNC_INTERVAL_SECONDS = int(os.getenv("SYNC_INTERVAL_SECONDS", "60"))  # scheduler interval

# -----------------------------
# SQLAlchemy setup
# -----------------------------
Base = declarative_base()
engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


# -----------------------------
# Models
# -----------------------------
class CustomerKey(Base):
    __tablename__ = "customer_keys"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(String(128), unique=True, nullable=False)
    private_pem = Column(Text, nullable=False)  # WARNING: store encrypted in production
    public_pem = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(String(128), unique=True, nullable=False)
    customer_id = Column(String(128), nullable=False)
    encrypted = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class KeywordIndex(Base):
    __tablename__ = "keyword_index"
    id = Column(Integer, primary_key=True)
    keyword = Column(String(255), index=True, nullable=False)
    message_id = Column(String(128), ForeignKey("messages.message_id"), nullable=False)


class PartnerMessage(Base):
    __tablename__ = "partner_messages"
    id = Column(Integer, primary_key=True)
    message_id = Column(String(128), unique=True, nullable=False)
    content = Column(Text, nullable=False)
    synced_at = Column(DateTime(timezone=True), server_default=func.now())


# create tables
Base.metadata.create_all(bind=engine)


# -----------------------------
# KMS (persist keys in DB) - demo
# -----------------------------
class KMS:
    def __init__(self, db_session_factory):
        self.db_session_factory = db_session_factory

    def generate_key_pair(self, customer_id: str):
        with self.db_session_factory() as db:
            existing = db.query(CustomerKey).filter_by(customer_id=customer_id).first()
            if existing:
                return  # already exists

            private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            public_key = private_key.public_key()

            private_pem = private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()  # demo only! encrypt in prod
            ).decode()

            public_pem = public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo
            ).decode()

            ck = CustomerKey(customer_id=customer_id, private_pem=private_pem, public_pem=public_pem)
            db.add(ck)
            db.commit()

    def get_public_key(self, customer_id: str):
        with self.db_session_factory() as db:
            ck = db.query(CustomerKey).filter_by(customer_id=customer_id).first()
            if not ck:
                raise ValueError("Customer key not found")
            pub = serialization.load_pem_public_key(ck.public_pem.encode())
            return pub

    def get_private_key(self, customer_id: str):
        with self.db_session_factory() as db:
            ck = db.query(CustomerKey).filter_by(customer_id=customer_id).first()
            if not ck:
                raise ValueError("Customer key not found")
            priv = serialization.load_pem_private_key(ck.private_pem.encode(), password=None)
            return priv


# -----------------------------
# Sensitive Layer
# -----------------------------
class SensitiveLayer:
    def __init__(self, kms: KMS):
        self.kms = kms

    def encrypt(self, customer_id: str, message: str) -> str:
        public_key = self.kms.get_public_key(customer_id)
        encrypted = public_key.encrypt(
            message.encode("utf-8"),
            padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
        )
        return base64.b64encode(encrypted).decode()

    def decrypt(self, customer_id: str, encrypted_message: str) -> str:
        private_key = self.kms.get_private_key(customer_id)
        decrypted = private_key.decrypt(
            base64.b64decode(encrypted_message),
            padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
        )
        return decrypted.decode("utf-8")


# -----------------------------
# App, DB helpers, search/index logic
# -----------------------------
app = FastAPI(title="Secure Chat Flow - MySQL + SQLAlchemy Demo")

kms = KMS(SessionLocal)
sensitive = SensitiveLayer(kms)


def index_message_db(db: Session, message_id: str, keywords: List[str]):
    for kw in keywords:
        kw_clean = kw.strip().lower()
        if kw_clean == "":
            continue
        idx = KeywordIndex(keyword=kw_clean, message_id=message_id)
        db.add(idx)
    db.commit()


# -----------------------------
# Request/Response schemas
# -----------------------------
class SendMessageRequest(BaseModel):
    message_id: str
    customer_id: str
    content: str
    keywords: List[str]


class SearchResponseItem(BaseModel):
    message_id: str
    content: str


# -----------------------------
# Endpoints
# -----------------------------
@app.post("/generate_key/{customer_id}")
def generate_key(customer_id: str):
    try:
        kms.generate_key_pair(customer_id)
        return {"status": "ok", "customer_id": customer_id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/send_message")
def send_message(req: SendMessageRequest):
    with SessionLocal() as db:
        # ensure key exists
        try:
            kms.get_public_key(req.customer_id)
        except Exception:
            raise HTTPException(status_code=400, detail="public key not found. generate key first")

        encrypted = sensitive.encrypt(req.customer_id, req.content)
        # save message
        msg = Message(message_id=req.message_id, customer_id=req.customer_id, encrypted=encrypted)
        db.add(msg)
        db.commit()
        # index keywords
        index_message_db(db, req.message_id, req.keywords)
        return {"status": "ok", "message_id": req.message_id}


@app.get("/search", response_model=List[SearchResponseItem])
def search_messages(keyword: str):
    with SessionLocal() as db:
        kw = keyword.strip().lower()
        rows = db.query(KeywordIndex).filter(KeywordIndex.keyword == kw).all()
        results = []
        for r in rows:
            msg = db.query(Message).filter_by(message_id=r.message_id).first()
            if not msg:
                continue
            try:
                decrypted = sensitive.decrypt(msg.customer_id, msg.encrypted)
            except Exception as e:
                decrypted = f"<decrypt_error: {str(e)}>"
            results.append(SearchResponseItem(message_id=msg.message_id, content=decrypted))
        return results


@app.post("/sync_partner")
def sync_partner():
    """Immediate sync endpoint: decrypt all messages and store into partner_messages table"""
    with SessionLocal() as db:
        messages = db.query(Message).all()
        synced = []
        for m in messages:
            try:
                content = sensitive.decrypt(m.customer_id, m.encrypted)
            except Exception as e:
                content = f"<decrypt_error: {str(e)}>"
            # upsert to partner_messages
            existing = db.query(PartnerMessage).filter_by(message_id=m.message_id).first()
            if existing:
                existing.content = content
                existing.synced_at = datetime.now(timezone.utc)
            else:
                pm = PartnerMessage(message_id=m.message_id, content=content, synced_at=datetime.now(timezone.utc))
                db.add(pm)
            synced.append(m.message_id)
        db.commit()
        return {"status": "synced", "synced_count": len(synced), "message_ids": synced}


@app.get("/partner_messages")
def list_partner_messages():
    with SessionLocal() as db:
        rows = db.query(PartnerMessage).all()
        return [{"message_id": r.message_id, "content": r.content, "synced_at": r.synced_at.isoformat()} for r in rows]


# -----------------------------
# Scheduler: periodic sync to partner (decrypt+sync)
# -----------------------------
def scheduled_sync_job():
    print(f"[{datetime.now()}] scheduled_sync_job running...")
    with SessionLocal() as db:
        messages = db.query(Message).all()
        for m in messages:
            try:
                content = sensitive.decrypt(m.customer_id, m.encrypted)
            except Exception as e:
                content = f"<decrypt_error: {str(e)}>"
            existing = db.query(PartnerMessage).filter_by(message_id=m.message_id).first()
            if existing:
                existing.content = content
                existing.synced_at = datetime.now(timezone.utc)
            else:
                pm = PartnerMessage(message_id=m.message_id, content=content, synced_at=datetime.now(timezone.utc))
                db.add(pm)
        db.commit()
    print(f"[{datetime.now()}] scheduled_sync_job finished.")


scheduler = BackgroundScheduler()
scheduler.add_job(scheduled_sync_job, "interval", seconds=SYNC_INTERVAL_SECONDS, id="sync_job", replace_existing=True)
scheduler.start()


# -----------------------------
# On shutdown: stop scheduler
# -----------------------------
@app.on_event("shutdown")
def shutdown_event():
    try:
        scheduler.shutdown(wait=False)
    except Exception:
        pass
    print("Scheduler shut down.")

@app.get("/")
def read_root():
    return {"message": "KMS Demo API đang chạy ✅"}
