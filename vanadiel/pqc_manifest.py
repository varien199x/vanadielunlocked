"""2027 CNSA 2.0 supply-chain manifest signing and verification.

Uses NIST FIPS 204 ML-DSA-87 signatures and SHA-384 file digests via Python's
`cryptography` package.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.mldsa import (
    MLDSA87PrivateKey,
    MLDSA87PublicKey,
)

MANIFEST_SCHEMA = "vanadiel.pqc.manifest.v2"
SIGNATURE_ALGORITHM = "ML-DSA-87"
HASH_ALGORITHM = "SHA-384"
SIGNATURE_DOMAIN = b"vanadiel-unlocked:kit-manifest:v2\x00"
DEFAULT_MANIFEST_FILENAME = "kit-manifest.pqc.json"


@dataclass(frozen=True)
class ManifestVerificationResult:
    """Structured result from verifying a signed kit manifest."""

    valid: bool
    manifest_path: str
    signature_valid: bool
    algorithm: str
    hash_algorithm: str
    public_key_fingerprint: str
    checked_files: list[str] = field(default_factory=list)
    missing_files: list[str] = field(default_factory=list)
    tampered_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "manifest_path": self.manifest_path,
            "signature_valid": self.signature_valid,
            "algorithm": self.algorithm,
            "hash_algorithm": self.hash_algorithm,
            "public_key_fingerprint": self.public_key_fingerprint,
            "checked_files": list(self.checked_files),
            "missing_files": list(self.missing_files),
            "tampered_files": list(self.tampered_files),
            "errors": list(self.errors),
        }


def sha384_file(path: Path) -> tuple[str, int]:
    """Compute SHA-384 hex digest and byte length of a file."""
    digest = hashlib.sha384()
    total_bytes = 0
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
            total_bytes += len(chunk)
    return digest.hexdigest(), total_bytes


def public_key_fingerprint(public_key_bytes: bytes) -> str:
    """Return a SHA-384 hex fingerprint for an ML-DSA-87 public key."""
    return hashlib.sha384(public_key_bytes).hexdigest()


def generate_signing_keypair() -> tuple[bytes, bytes]:
    """Generate a fresh FIPS 204 ML-DSA-87 keypair returning (seed_bytes, public_bytes)."""
    private_key = MLDSA87PrivateKey.generate()
    return private_key.private_bytes_raw(), private_key.public_key().public_bytes_raw()


def load_or_create_signing_key(key_path: Path) -> MLDSA87PrivateKey:
    """Load an ML-DSA-87 private key seed from disk or generate a new one."""
    key_path = Path(key_path)
    if key_path.exists():
        raw = base64.b64decode(key_path.read_text(encoding="utf-8").strip())
        return MLDSA87PrivateKey.from_seed_bytes(raw)
    private_key = MLDSA87PrivateKey.generate()
    key_path.parent.mkdir(parents=True, exist_ok=True)
    seed_b64 = base64.b64encode(private_key.private_bytes_raw()).decode("ascii")
    key_path.write_text(seed_b64 + "\n", encoding="utf-8")
    return private_key


def _canonical_payload_bytes(payload: dict[str, Any]) -> bytes:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return SIGNATURE_DOMAIN + canonical


def _relative_posix(file_path: Path, root_dir: Path) -> str:
    resolved_root = root_dir.resolve()
    resolved_file = file_path.resolve()
    rel = resolved_file.relative_to(resolved_root)
    return rel.as_posix()


def sign_manifest(
    root_dir: Path,
    files: Iterable[Path],
    *,
    manifest_path: Path | None = None,
    private_key: MLDSA87PrivateKey | None = None,
    seed_bytes: bytes | None = None,
    kit_version: str = "2.0.0",
) -> tuple[Path, dict[str, Any]]:
    """Hash all managed files with SHA-384 and sign the manifest with ML-DSA-87."""
    root_dir = Path(root_dir).resolve()
    out_path = Path(manifest_path) if manifest_path else (root_dir / DEFAULT_MANIFEST_FILENAME)

    if private_key is None:
        if seed_bytes is not None:
            private_key = MLDSA87PrivateKey.from_seed_bytes(seed_bytes)
        else:
            private_key = MLDSA87PrivateKey.generate()

    pub_bytes = private_key.public_key().public_bytes_raw()
    pub_b64 = base64.b64encode(pub_bytes).decode("ascii")
    pub_fp = public_key_fingerprint(pub_bytes)

    file_entries: dict[str, dict[str, Any]] = {}
    unique_paths = sorted(
        {Path(p).resolve() for p in files},
        key=lambda p: _relative_posix(p, root_dir),
    )
    for file_path in unique_paths:
        if not file_path.is_file():
            raise FileNotFoundError(f"Cannot sign missing artifact: {file_path}")
        rel = _relative_posix(file_path, root_dir)
        digest_hex, size_bytes = sha384_file(file_path)
        file_entries[rel] = {
            "sha384": digest_hex,
            "size_bytes": size_bytes,
        }

    payload: dict[str, Any] = {
        "schema": MANIFEST_SCHEMA,
        "kit_version": kit_version,
        "algorithm": SIGNATURE_ALGORITHM,
        "hash_algorithm": HASH_ALGORITHM,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "public_key_b64": pub_b64,
        "public_key_sha384": pub_fp,
        "files": file_entries,
    }

    signature = private_key.sign(_canonical_payload_bytes(payload))
    document: dict[str, Any] = {
        "payload": payload,
        "signature_b64": base64.b64encode(signature).decode("ascii"),
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return out_path, document


def verify_manifest(
    manifest_path: Path,
    *,
    root_dir: Path | None = None,
    expected_public_key_b64: str | None = None,
) -> ManifestVerificationResult:
    """Verify ML-DSA-87 signature and SHA-384 digests of every file in a manifest."""
    manifest_path = Path(manifest_path)
    base_dir = Path(root_dir).resolve() if root_dir else manifest_path.parent.resolve()

    if not manifest_path.is_file():
        return ManifestVerificationResult(
            valid=False,
            manifest_path=str(manifest_path),
            signature_valid=False,
            algorithm="",
            hash_algorithm="",
            public_key_fingerprint="",
            errors=[f"Manifest not found: {manifest_path}"],
        )

    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
        payload = document["payload"]
        signature_b64 = document["signature_b64"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return ManifestVerificationResult(
            valid=False,
            manifest_path=str(manifest_path),
            signature_valid=False,
            algorithm="",
            hash_algorithm="",
            public_key_fingerprint="",
            errors=[f"Malformed manifest JSON: {exc}"],
        )

    errors: list[str] = []
    schema = str(payload.get("schema", ""))
    algorithm = str(payload.get("algorithm", ""))
    hash_algorithm = str(payload.get("hash_algorithm", ""))

    if schema != MANIFEST_SCHEMA:
        errors.append(f"Unsupported manifest schema: {schema!r}")
    if algorithm != SIGNATURE_ALGORITHM:
        errors.append(f"Unsupported signature algorithm: {algorithm!r} (expected {SIGNATURE_ALGORITHM})")
    if hash_algorithm != HASH_ALGORITHM:
        errors.append(f"Unsupported hash algorithm: {hash_algorithm!r} (expected {HASH_ALGORITHM})")

    pub_b64 = str(payload.get("public_key_b64", ""))
    if expected_public_key_b64 is not None and not hmac.compare_digest(
        pub_b64, expected_public_key_b64.strip()
    ):
        errors.append("Manifest public key does not match expected pinned public key")

    signature_valid = False
    pub_fp = ""
    try:
        pub_bytes = base64.b64decode(pub_b64, validate=True)
        pub_fp = public_key_fingerprint(pub_bytes)
        declared_fp = str(payload.get("public_key_sha384", ""))
        if declared_fp and not hmac.compare_digest(pub_fp, declared_fp):
            errors.append("Declared public_key_sha384 does not match public_key_b64")

        sig_bytes = base64.b64decode(signature_b64, validate=True)
        pub_key = MLDSA87PublicKey.from_public_bytes(pub_bytes)
        pub_key.verify(sig_bytes, _canonical_payload_bytes(payload))
        signature_valid = True
    except InvalidSignature:
        errors.append("ML-DSA-87 signature verification failed (manifest tampered or invalid signature)")
    except (ValueError, TypeError) as exc:
        errors.append(f"Invalid ML-DSA-87 key or signature encoding: {exc}")

    checked_files: list[str] = []
    missing_files: list[str] = []
    tampered_files: list[str] = []

    files_map = payload.get("files")
    if not isinstance(files_map, dict) or not files_map:
        errors.append("Manifest contains no signed file entries")
    else:
        for rel_path, meta in files_map.items():
            if not isinstance(rel_path, str) or not isinstance(meta, dict):
                errors.append(f"Invalid file entry: {rel_path!r}")
                continue

            candidate = (base_dir / rel_path).resolve()
            try:
                candidate.relative_to(base_dir)
            except ValueError:
                errors.append(f"Path traversal rejected in manifest entry: {rel_path}")
                tampered_files.append(rel_path)
                continue

            if not candidate.is_file():
                missing_files.append(rel_path)
                continue

            actual_digest, actual_size = sha384_file(candidate)
            expected_digest = str(meta.get("sha384", ""))
            expected_size = meta.get("size_bytes")

            if not hmac.compare_digest(actual_digest, expected_digest) or actual_size != expected_size:
                tampered_files.append(rel_path)
            else:
                checked_files.append(rel_path)

    if missing_files:
        errors.append(f"Missing signed files: {', '.join(missing_files)}")
    if tampered_files:
        errors.append(f"SHA-384 digest mismatch: {', '.join(tampered_files)}")

    is_valid = signature_valid and not errors and not missing_files and not tampered_files
    return ManifestVerificationResult(
        valid=is_valid,
        manifest_path=str(manifest_path),
        signature_valid=signature_valid,
        algorithm=algorithm,
        hash_algorithm=hash_algorithm,
        public_key_fingerprint=pub_fp,
        checked_files=checked_files,
        missing_files=missing_files,
        tampered_files=tampered_files,
        errors=errors,
    )
