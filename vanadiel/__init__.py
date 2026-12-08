"""Vanadiel Unlocked v2 — Offline solo FFXI (LandSandBoat) kit."""

from vanadiel.config import (
    DEFAULT_INSTALL_PATH,
    PRESETS,
    DatabaseConfig,
    InstallConfig,
    SoloBoostConfig,
    SoloPreset,
    get_preset,
)
from vanadiel.landsandboat import InstallReport, StepResult, StepStatus, install_kit
from vanadiel.pqc_manifest import (
    DEFAULT_MANIFEST_FILENAME,
    HASH_ALGORITHM,
    SIGNATURE_ALGORITHM,
    ManifestVerificationResult,
    generate_signing_keypair,
    sign_manifest,
    verify_manifest,
)
from vanadiel.preflight import CheckResult, CheckStatus, PreflightReport, run_preflight

__version__ = "2.0.0"
APP_NAME = "Vanadiel Unlocked"

__all__ = [
    "APP_NAME",
    "__version__",
    "DEFAULT_INSTALL_PATH",
    "DEFAULT_MANIFEST_FILENAME",
    "HASH_ALGORITHM",
    "SIGNATURE_ALGORITHM",
    "PRESETS",
    "DatabaseConfig",
    "InstallConfig",
    "SoloBoostConfig",
    "SoloPreset",
    "get_preset",
    "InstallReport",
    "StepResult",
    "StepStatus",
    "install_kit",
    "ManifestVerificationResult",
    "generate_signing_keypair",
    "sign_manifest",
    "verify_manifest",
    "CheckResult",
    "CheckStatus",
    "PreflightReport",
    "run_preflight",
]
