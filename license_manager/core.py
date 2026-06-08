from __future__ import annotations

import base64
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


LICENSE_PREFIX = 'AISL1'
PRIVATE_KEY_FILE = 'private_key.pem'
PUBLIC_KEY_FILE = 'public_key.pem'


class LicenseError(RuntimeError):
    pass


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str:
    return value.astimezone(timezone.utc).isoformat() if value else ''


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _user_home_dir() -> Path:
    override = os.getenv('AI_SUBTITLE_HOME', '').strip()
    return Path(override) if override else _storage_dir(Path.home() / '.ai_subtitle_translator', '.ai_subtitle_translator')


def _admin_home_dir() -> Path:
    override = os.getenv('AI_SUBTITLE_ADMIN_HOME', '').strip()
    return Path(override) if override else _storage_dir(Path.home() / '.ai_subtitle_translator_admin', '.ai_subtitle_translator_admin')


def _storage_dir(primary: Path, fallback_name: str) -> Path:
    try:
        primary.mkdir(parents=True, exist_ok=True)
        return primary
    except PermissionError:
        fallback = Path.cwd() / fallback_name
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _package_public_key_path() -> Path:
    return Path(__file__).with_name(PUBLIC_KEY_FILE)


def _default_public_key_path() -> Path:
    override = os.getenv('AI_SUBTITLE_PUBLIC_KEY', '').strip()
    if override:
        return Path(override)
    package_key = _package_public_key_path()
    if package_key.exists():
        return package_key
    return _user_home_dir() / PUBLIC_KEY_FILE


def _admin_private_key_path() -> Path:
    return _admin_home_dir() / PRIVATE_KEY_FILE


def _admin_public_key_path() -> Path:
    return _admin_home_dir() / PUBLIC_KEY_FILE


def _crypto():
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
    except Exception as exc:  # pragma: no cover - dependency guard
        raise LicenseError('cryptography is required for RSA license keys. Install requirements first.') from exc
    return hashes, padding, rsa, serialization


def _canonical_payload(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')


def generate_admin_keypair(force: bool = False) -> tuple[Path, Path]:
    hashes, padding, rsa, serialization = _crypto()
    private_path = _admin_private_key_path()
    public_path = _admin_public_key_path()
    private_path.parent.mkdir(parents=True, exist_ok=True)
    keys_exist = private_path.exists() and public_path.exists()
    keys_have_content = keys_exist and private_path.stat().st_size > 0 and public_path.stat().st_size > 0
    if keys_have_content and not force:
        return private_path, public_path

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return private_path, public_path


def _load_private_key():
    hashes, padding, rsa, serialization = _crypto()
    private_path, _ = generate_admin_keypair()
    return serialization.load_pem_private_key(private_path.read_bytes(), password=None)


def _load_public_key(path: str | Path | None = None):
    hashes, padding, rsa, serialization = _crypto()
    public_path = Path(path) if path else _default_public_key_path()
    if not public_path.exists():
        raise LicenseError(f'Public license key is missing: {public_path}')
    return serialization.load_pem_public_key(public_path.read_bytes())


def _sign_payload(payload: dict[str, Any]) -> str:
    hashes, padding, rsa, serialization = _crypto()
    private_key = _load_private_key()
    signature = private_key.sign(
        _canonical_payload(payload),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.urlsafe_b64encode(signature).decode('ascii').rstrip('=')


def _verify_payload(payload: dict[str, Any], signature_text: str, public_key_path: str | Path | None = None) -> None:
    hashes, padding, rsa, serialization = _crypto()
    public_key = _load_public_key(public_key_path)
    try:
        signature = base64.urlsafe_b64decode(signature_text + ('=' * (-len(signature_text) % 4)))
        public_key.verify(signature, _canonical_payload(payload), padding.PKCS1v15(), hashes.SHA256())
    except Exception as exc:
        raise LicenseError('License signature is invalid.') from exc


def encode_license_key(payload: dict[str, Any], signature: str | None = None) -> str:
    body = json.dumps(payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')
    encoded = base64.urlsafe_b64encode(body).decode('ascii').rstrip('=')
    return f'{LICENSE_PREFIX}.{encoded}.{signature or _sign_payload(payload)}'


def decode_license_key(key: str, public_key_path: str | Path | None = None) -> dict[str, Any]:
    parts = [part.strip() for part in key.strip().split('.')]
    if len(parts) != 3 or parts[0] != LICENSE_PREFIX:
        raise LicenseError('Invalid license key format.')
    encoded, signature = parts[1], parts[2]
    padding = '=' * (-len(encoded) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(encoded + padding).decode('utf-8'))
    except Exception as exc:
        raise LicenseError('License key payload is unreadable.') from exc
    if not isinstance(payload, dict):
        raise LicenseError('License key payload is invalid.')
    _verify_payload(payload, signature, public_key_path)
    return payload


@dataclass(slots=True)
class LicenseInfo:
    key: str
    customer: str
    product: str
    plan: str
    issued_at: str
    expires_at: str
    status: str = 'active'
    notes: str = ''

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> 'LicenseInfo':
        return cls(
            key=str(payload.get('key', '')).strip(),
            customer=str(payload.get('customer', '')).strip(),
            product=str(payload.get('product', 'AI Subtitle Translator')).strip(),
            plan=str(payload.get('plan', 'standard')).strip(),
            issued_at=str(payload.get('issued_at', '')).strip(),
            expires_at=str(payload.get('expires_at', '')).strip(),
            status=str(payload.get('status', 'active')).strip() or 'active',
            notes=str(payload.get('notes', '')).strip(),
        )

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)

    def expiry_datetime(self) -> datetime | None:
        return _parse_iso(self.expires_at)

    def is_expired(self, now: datetime | None = None) -> bool:
        expiry = self.expiry_datetime()
        if expiry is None:
            return False
        return expiry <= (now or _utc_now())

    def is_valid(self, now: datetime | None = None) -> bool:
        return self.status.lower() == 'active' and not self.is_expired(now)


def build_license_info(
    customer: str,
    plan: str = 'standard',
    days_valid: int = 365,
    notes: str = '',
) -> LicenseInfo:
    issued_at = _utc_now()
    expires_at = issued_at + timedelta(days=max(1, days_valid))
    payload = {
        'customer': customer.strip(),
        'product': 'AI Subtitle Translator',
        'plan': plan.strip() or 'standard',
        'issued_at': _iso(issued_at),
        'expires_at': _iso(expires_at),
        'status': 'active',
        'notes': notes.strip(),
    }
    payload['key'] = encode_license_key(payload)
    return LicenseInfo.from_payload(payload)


class UserLicenseStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else _user_home_dir() / 'license.json'
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> LicenseInfo | None:
        if not self.path.exists():
            return None
        raw = json.loads(self.path.read_text(encoding='utf-8'))
        if isinstance(raw, dict):
            return LicenseInfo.from_payload(raw)
        return None

    def save(self, license_info: LicenseInfo) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(license_info.to_payload(), indent=2, ensure_ascii=False), encoding='utf-8')

    def activate(self, key: str) -> LicenseInfo:
        payload = decode_license_key(key)
        payload['key'] = key.strip()
        info = LicenseInfo.from_payload(payload)
        if info.product != 'AI Subtitle Translator':
            raise LicenseError('This license does not match this product.')
        if not info.is_valid():
            raise LicenseError('This license is expired or inactive.')
        self.save(info)
        return info

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()


class AdminLicenseRegistry:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else _admin_home_dir() / 'licenses.json'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._save_all([])

    def _load_all(self) -> list[LicenseInfo]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return []
        if not isinstance(raw, list):
            return []
        return [LicenseInfo.from_payload(item) for item in raw if isinstance(item, dict)]

    def _save_all(self, licenses: list[LicenseInfo]) -> None:
        self.path.write_text(
            json.dumps([item.to_payload() for item in licenses], ensure_ascii=False, indent=2),
            encoding='utf-8',
        )

    def issue_license(self, customer: str, plan: str = 'standard', days_valid: int = 365, notes: str = '') -> LicenseInfo:
        info = build_license_info(customer=customer, plan=plan, days_valid=days_valid, notes=notes)
        licenses = self._load_all()
        licenses = [item for item in licenses if item.key != info.key]
        licenses.insert(0, info)
        self._save_all(licenses)
        return info

    def list_licenses(self) -> list[LicenseInfo]:
        return self._load_all()

    def find_license(self, key: str) -> LicenseInfo | None:
        for item in self._load_all():
            if item.key == key.strip():
                return item
        return None

    def set_status(self, key: str, status: str) -> None:
        licenses = self._load_all()
        updated = False
        for index, item in enumerate(licenses):
            if item.key == key.strip():
                licenses[index] = LicenseInfo(
                    key=item.key,
                    customer=item.customer,
                    product=item.product,
                    plan=item.plan,
                    issued_at=item.issued_at,
                    expires_at=item.expires_at,
                    status=status.strip() or 'active',
                    notes=item.notes,
                )
                updated = True
                break
        if updated:
            self._save_all(licenses)

    def validate(self, key: str) -> LicenseInfo:
        info = LicenseInfo.from_payload({**decode_license_key(key, _admin_public_key_path()), 'key': key.strip()})
        if info.product != 'AI Subtitle Translator':
            raise LicenseError('This license does not belong to this product.')
        if info.is_expired():
            raise LicenseError('This license has expired.')
        stored = self.find_license(key)
        if stored is None:
            raise LicenseError('This key is not registered in the admin database.')
        if stored.status.lower() != 'active':
            raise LicenseError(f'License status is {stored.status}.')
        return stored
