"""Configuration models, solo balance presets, and JSON persistence."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping

DEFAULT_INSTALL_PATH = Path(r"C:\FFXI")
DEFAULT_LSB_REPO = "https://github.com/LandSandBoat/server.git"
DEFAULT_LSB_BRANCH = "base"

# UI selector tables preserved for interactive customization
XP_RATES: dict[str, float] = {
    "1x (Retail)": 1.0,
    "2x (Moderate)": 2.0,
    "4x (Fast)": 4.0,
    "8x (Very Fast)": 8.0,
}

MOB_DIFFICULTY: dict[str, dict[str, float]] = {
    "Normal (Retail)": {"hp": 1.0, "stat": 1.0},
    "Easy (2x weaker)": {"hp": 0.5, "stat": 0.5},
    "Trivial (4x weaker)": {"hp": 0.25, "stat": 0.25},
}

STARTING_GIL: dict[str, int] = {
    "10,000 (Retail-ish)": 10_000,
    "100,000 (Comfortable)": 100_000,
    "1,000,000 (Rich)": 1_000_000,
}


@dataclass(frozen=True)
class SoloBoostConfig:
    """Parameters for the LandSandBoat solo_boost Lua module."""

    enabled: bool = True
    hp_mp_boost_percent: int = 200
    stat_boost: int = 50
    acc_att_def_boost: int = 200
    regen_per_tick: int = 100
    refresh_per_tick: int = 100

    def validate(self) -> None:
        for attr in (
            "hp_mp_boost_percent",
            "stat_boost",
            "acc_att_def_boost",
            "regen_per_tick",
            "refresh_per_tick",
        ):
            if getattr(self, attr) < 0:
                raise ValueError(f"SoloBoostConfig.{attr} must be >= 0")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SoloBoostConfig:
        cfg = cls(
            enabled=bool(data.get("enabled", True)),
            hp_mp_boost_percent=int(data.get("hp_mp_boost_percent", 200)),
            stat_boost=int(data.get("stat_boost", 50)),
            acc_att_def_boost=int(data.get("acc_att_def_boost", 200)),
            regen_per_tick=int(data.get("regen_per_tick", 100)),
            refresh_per_tick=int(data.get("refresh_per_tick", 100)),
        )
        cfg.validate()
        return cfg


@dataclass(frozen=True)
class SoloPreset:
    """Named solo gameplay balance preset."""

    name: str
    description: str
    exp_rate: float = 4.0
    mob_hp_multiplier: float = 0.25
    mob_stat_multiplier: float = 0.25
    drop_rate_multiplier: float = 2.0
    start_gil: int = 100_000
    level_cap: int = 99
    unlock_all_jobs: bool = True
    unlock_all_maps: bool = True
    unlock_trusts_without_quests: bool = True
    solo_boost: SoloBoostConfig = field(default_factory=SoloBoostConfig)

    def validate(self) -> None:
        if self.exp_rate <= 0:
            raise ValueError("exp_rate must be > 0")
        if self.mob_hp_multiplier <= 0 or self.mob_stat_multiplier <= 0:
            raise ValueError("mob multipliers must be > 0")
        if self.drop_rate_multiplier <= 0:
            raise ValueError("drop_rate_multiplier must be > 0")
        if self.start_gil < 0:
            raise ValueError("start_gil must be >= 0")
        if not (1 <= self.level_cap <= 99):
            raise ValueError("level_cap must be between 1 and 99")
        self.solo_boost.validate()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SoloPreset:
        boost_raw = data.get("solo_boost", {})
        preset = cls(
            name=str(data.get("name", "custom")),
            description=str(data.get("description", "Custom solo preset")),
            exp_rate=float(data.get("exp_rate", 4.0)),
            mob_hp_multiplier=float(data.get("mob_hp_multiplier", 0.25)),
            mob_stat_multiplier=float(data.get("mob_stat_multiplier", 0.25)),
            drop_rate_multiplier=float(data.get("drop_rate_multiplier", 2.0)),
            start_gil=int(data.get("start_gil", 100_000)),
            level_cap=int(data.get("level_cap", 99)),
            unlock_all_jobs=bool(data.get("unlock_all_jobs", True)),
            unlock_all_maps=bool(data.get("unlock_all_maps", True)),
            unlock_trusts_without_quests=bool(
                data.get("unlock_trusts_without_quests", True)
            ),
            solo_boost=SoloBoostConfig.from_dict(boost_raw),
        )
        preset.validate()
        return preset


PRESETS: dict[str, SoloPreset] = {
    "solo-relaxed": SoloPreset(
        name="solo-relaxed",
        description="4x XP, 4x weaker mobs, 100k gil, all jobs/maps/trusts, full SoloBoost",
        exp_rate=4.0,
        mob_hp_multiplier=0.25,
        mob_stat_multiplier=0.25,
        drop_rate_multiplier=2.0,
        start_gil=100_000,
        level_cap=99,
        unlock_all_jobs=True,
        unlock_all_maps=True,
        unlock_trusts_without_quests=True,
        solo_boost=SoloBoostConfig(
            enabled=True,
            hp_mp_boost_percent=200,
            stat_boost=50,
            acc_att_def_boost=200,
            regen_per_tick=100,
            refresh_per_tick=100,
        ),
    ),
    "solo-balanced": SoloPreset(
        name="solo-balanced",
        description="2x XP, 2x weaker mobs, 50k gil, moderate SoloBoost",
        exp_rate=2.0,
        mob_hp_multiplier=0.5,
        mob_stat_multiplier=0.5,
        drop_rate_multiplier=1.5,
        start_gil=50_000,
        level_cap=99,
        unlock_all_jobs=True,
        unlock_all_maps=True,
        unlock_trusts_without_quests=True,
        solo_boost=SoloBoostConfig(
            enabled=True,
            hp_mp_boost_percent=100,
            stat_boost=25,
            acc_att_def_boost=100,
            regen_per_tick=40,
            refresh_per_tick=40,
        ),
    ),
    "story-tour": SoloPreset(
        name="story-tour",
        description="8x XP, 4x weaker mobs, 1M gil, heavy SoloBoost for story playthrough",
        exp_rate=8.0,
        mob_hp_multiplier=0.25,
        mob_stat_multiplier=0.25,
        drop_rate_multiplier=3.0,
        start_gil=1_000_000,
        level_cap=99,
        unlock_all_jobs=True,
        unlock_all_maps=True,
        unlock_trusts_without_quests=True,
        solo_boost=SoloBoostConfig(
            enabled=True,
            hp_mp_boost_percent=300,
            stat_boost=75,
            acc_att_def_boost=300,
            regen_per_tick=150,
            refresh_per_tick=150,
        ),
    ),
    "retail-plus": SoloPreset(
        name="retail-plus",
        description="1x XP, retail mob tuning, 10k gil, SoloBoost disabled",
        exp_rate=1.0,
        mob_hp_multiplier=1.0,
        mob_stat_multiplier=1.0,
        drop_rate_multiplier=1.0,
        start_gil=10_000,
        level_cap=99,
        unlock_all_jobs=False,
        unlock_all_maps=False,
        unlock_trusts_without_quests=False,
        solo_boost=SoloBoostConfig(enabled=False),
    ),
}


def get_preset(name: str) -> SoloPreset:
    """Return a named solo preset or raise KeyError with available names."""
    if name not in PRESETS:
        valid = ", ".join(sorted(PRESETS))
        raise KeyError(f"Unknown preset '{name}'. Available presets: {valid}")
    return PRESETS[name]


@dataclass(frozen=True)
class DatabaseConfig:
    """MariaDB connection and binary location settings."""

    host: str = "127.0.0.1"
    port: int = 3306
    database: str = "xidb"
    username: str = "root"
    password: str = ""
    mariadb_bin: str = r"C:\Program Files\MariaDB 11.4\bin"

    def validate(self) -> None:
        if not (1 <= self.port <= 65535):
            raise ValueError(f"Invalid database port: {self.port}")
        if not self.database.replace("_", "").isalnum():
            raise ValueError(f"Database name must be alphanumeric/underscore: {self.database}")
        if not self.username:
            raise ValueError("Database username cannot be empty")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DatabaseConfig:
        cfg = cls(
            host=str(data.get("host", "127.0.0.1")),
            port=int(data.get("port", 3306)),
            database=str(data.get("database", "xidb")),
            username=str(data.get("username", "root")),
            password=str(data.get("password", "")),
            mariadb_bin=str(data.get("mariadb_bin", r"C:\Program Files\MariaDB 11.4\bin")),
        )
        cfg.validate()
        return cfg


@dataclass
class InstallConfig:
    """Complete typed configuration for a Vanadiel Unlocked v2 installation."""

    install_path: Path = DEFAULT_INSTALL_PATH
    preset: SoloPreset = field(default_factory=lambda: PRESETS["solo-relaxed"])
    db: DatabaseConfig = field(default_factory=DatabaseConfig)
    ffxi_path: Path | None = None
    pol_path: Path | None = None
    server_path: Path | None = None
    server_ip: str = "127.0.0.1"
    server_name: str = "VanadielUnlocked"
    clone_landsandboat: bool = False
    landsandboat_repo: str = DEFAULT_LSB_REPO
    landsandboat_branch: str = DEFAULT_LSB_BRANCH

    def __post_init__(self) -> None:
        self.install_path = Path(self.install_path)
        if self.ffxi_path is not None:
            self.ffxi_path = Path(self.ffxi_path)
        if self.pol_path is not None:
            self.pol_path = Path(self.pol_path)
        if self.server_path is not None:
            self.server_path = Path(self.server_path)
        self.validate()

    def validate(self) -> None:
        self.preset.validate()
        self.db.validate()
        if not self.server_ip.strip():
            raise ValueError("server_ip cannot be empty")
        if not self.server_name.strip():
            raise ValueError("server_name cannot be empty")

    @property
    def resolved_ffxi_path(self) -> Path:
        return self.ffxi_path or (self.install_path / "FINAL FANTASY XI")

    @property
    def resolved_pol_path(self) -> Path:
        return self.pol_path or (self.install_path / "SquareEnix" / "PlayOnlineViewer")

    @property
    def resolved_server_path(self) -> Path:
        return self.server_path or (self.install_path / "landsandboat")

    @property
    def backups_path(self) -> Path:
        return self.install_path / "backups"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "vanadiel.config.v2",
            "install_path": str(self.install_path),
            "ffxi_path": str(self.resolved_ffxi_path),
            "pol_path": str(self.resolved_pol_path),
            "server_path": str(self.resolved_server_path),
            "server_ip": self.server_ip,
            "server_name": self.server_name,
            "clone_landsandboat": self.clone_landsandboat,
            "landsandboat_repo": self.landsandboat_repo,
            "landsandboat_branch": self.landsandboat_branch,
            "preset": asdict(self.preset),
            "db": asdict(self.db),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> InstallConfig:
        preset_raw = data.get("preset")
        if isinstance(preset_raw, str):
            preset = get_preset(preset_raw)
        elif isinstance(preset_raw, Mapping):
            preset = SoloPreset.from_dict(preset_raw)
        else:
            preset = PRESETS["solo-relaxed"]

        db_raw = data.get("db", {})
        db = DatabaseConfig.from_dict(db_raw) if isinstance(db_raw, Mapping) else DatabaseConfig()

        return cls(
            install_path=Path(data.get("install_path", DEFAULT_INSTALL_PATH)),
            preset=preset,
            db=db,
            ffxi_path=Path(data["ffxi_path"]) if data.get("ffxi_path") else None,
            pol_path=Path(data["pol_path"]) if data.get("pol_path") else None,
            server_path=Path(data["server_path"]) if data.get("server_path") else None,
            server_ip=str(data.get("server_ip", "127.0.0.1")),
            server_name=str(data.get("server_name", "VanadielUnlocked")),
            clone_landsandboat=bool(data.get("clone_landsandboat", False)),
            landsandboat_repo=str(data.get("landsandboat_repo", DEFAULT_LSB_REPO)),
            landsandboat_branch=str(data.get("landsandboat_branch", DEFAULT_LSB_BRANCH)),
        )

    def save(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> InstallConfig:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)
