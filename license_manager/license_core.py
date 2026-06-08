from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

PREFIX = 'AISL1'

def generate_key_pair() -> tuple[bytes, bytes]:
    """Tạo cặp khóa RSA 2048-bit."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem

def create_license(private_key_pem: bytes, payload_dict: dict[str, Any]) -> str:
    """Tạo chuỗi License Key có chữ ký số RSA."""
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    
    payload_bytes = json.dumps(payload_dict, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode('ascii').rstrip('=')
    
    signature = private_key.sign(
        payload_bytes,
        padding.PKCS1v15(),
        hashes.SHA256()
    )
    signature_b64 = base64.urlsafe_b64encode(signature).decode('ascii').rstrip('=')
    
    return f'{PREFIX}.{payload_b64}.{signature_b64}'

def verify_license(public_key_pem: bytes, license_key: str) -> dict[str, Any]:
    """Xác thực License Key và trả về thông tin payload."""
    parts = license_key.split('.')
    if len(parts) != 3 or parts[0] != PREFIX:
        raise ValueError('Định dạng License Key không hợp lệ.')
    
    payload_b64, signature_b64 = parts[1], parts[2]
    payload_bytes = base64.urlsafe_b64decode(payload_b64 + '=' * (-len(payload_b64) % 4))
    signature_bytes = base64.urlsafe_b64decode(signature_b64 + '=' * (-len(signature_b64) % 4))
    
    public_key = serialization.load_pem_public_key(public_key_pem)
    try:
        public_key.verify(signature_bytes, payload_bytes, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as e:
        raise ValueError('Xác thực chữ ký License thất bại.') from e
        
    payload = json.loads(payload_bytes)
    expires_at_str = payload.get('expires_at')
    if expires_at_str:
        if datetime.now(timezone.utc) > datetime.fromisoformat(expires_at_str):
            raise ValueError('License Key đã hết hạn.')
            
    return payload