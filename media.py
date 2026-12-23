import uuid
import boto3
from botocore.config import Config
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_current_user
from config import settings
from models import User

router = APIRouter(prefix="/media", tags=["Media"])

def r2_client():
    if not settings.r2_ready:
        raise HTTPException(status_code=503, detail="Cloudflare R2 is not configured")
    return boto3.client("s3", endpoint_url=settings.r2_endpoint_url,
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name="auto", config=Config(signature_version="s3v4"))

class UploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)

@router.post("/presign-upload")
def presign_upload(data: UploadRequest, user: User = Depends(get_current_user)):
    allowed_prefix = ("image/", "video/", "audio/", "application/")
    if not data.content_type.startswith(allowed_prefix):
        raise HTTPException(415, "Unsupported content type")
    safe_name = data.filename.replace("/", "_").replace("\\", "_")
    key = f"users/{user.id}/{uuid.uuid4().hex}-{safe_name}"
    client = r2_client()
    url = client.generate_presigned_url("put_object", Params={
        "Bucket": settings.r2_bucket_name, "Key": key, "ContentType": data.content_type
    }, ExpiresIn=900)
    return {"key": key, "upload_url": url, "expires_in": 900}

class DownloadRequest(BaseModel):
    key: str

@router.post("/presign-download")
def presign_download(data: DownloadRequest, user: User = Depends(get_current_user)):
    if not data.key.startswith(f"users/{user.id}/") and not data.key.startswith("circles/"):
        raise HTTPException(403, "You cannot access this file")
    url = r2_client().generate_presigned_url("get_object", Params={
        "Bucket": settings.r2_bucket_name, "Key": data.key
    }, ExpiresIn=900)
    return {"download_url": url, "expires_in": 900}
