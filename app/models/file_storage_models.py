"""
File Storage Models
"""
from sqlalchemy import Column, Integer, String, BigInteger, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class FileStorage(Base):
    """File storage model for managing uploaded files"""
    __tablename__ = "file_storage"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    mime_type = Column(String(100), nullable=False)
    storage_type = Column(String(50), nullable=False, default="local", index=True)  # local, s3, minio
    s3_bucket = Column(String(255), nullable=True)
    s3_key = Column(String(500), nullable=True)
    file_metadata = Column(Text, nullable=True)  # JSON string for additional metadata (renamed from 'metadata' to avoid SQLAlchemy conflict)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    # Relationships
    organization = relationship("Organization", back_populates="file_storages")
    uploader = relationship("User", back_populates="file_uploads")
    # screenshots = relationship("Screenshot", back_populates="file_storage")  # TODO: Add file_storage_id to Screenshot
    # baselines = relationship("VisualBaseline", back_populates="file_storage")  # TODO: Add file_storage_id to VisualBaseline
