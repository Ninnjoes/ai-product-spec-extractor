"""
Typed Pydantic v2 Guardrail Schema for LLM E-Commerce Hardware Spec Extraction.
Enforces strict domain literals, positive numeric bounds (gt=0), unit normalization
(e.g., '1TB' -> 1024 GB, '15.6"' -> 15.6), and canonical brand/color formatting.
"""

import re
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


DeviceCategory = Literal["Notebook", "MacBook", "Mac mini", "Desktop", "Tablet", "Accessory"]


class ProductSpec(BaseModel):
    row_id: int = Field(ge=0, description="Zero-based input row identifier for deterministic join-back")
    brand: str = Field(
        min_length=2,
        max_length=32,
        description="Normalized uppercase manufacturer name (e.g., APPLE, ASUS, ACER, DELL, HP, LENOVO, MSI, GIGABYTE)",
    )
    device_type: DeviceCategory = Field(
        description="Hardware form-factor classification extracted strictly from title tokens"
    )
    ram_gb: Optional[int] = Field(
        default=None,
        gt=0,
        le=512,
        description="System memory in integer GB (null if absent from title; never hallucinate)",
    )
    storage_gb: Optional[int] = Field(
        default=None,
        gt=0,
        le=16384,
        description="Primary storage in integer GB (convert 1TB -> 1024, 2TB -> 2048; null if absent)",
    )
    screen_inch: Optional[float] = Field(
        default=None,
        gt=7.0,
        le=38.0,
        description="Display diagonal in inches (e.g., 13.0, 14.0, 15.0, 16.0; null for headless desktops like Mac mini)",
    )
    color: Optional[str] = Field(
        default=None,
        max_length=40,
        description="Title-cased chassis colorway if explicitly stated after model SKU (null if absent)",
    )

    @field_validator("brand", mode="before")
    @classmethod
    def normalize_brand(cls, v):
        if v is None:
            raise ValueError("brand cannot be null")
        cleaned = str(v).strip().upper()
        if not cleaned:
            raise ValueError("brand cannot be empty")
        return cleaned

    @field_validator("storage_gb", mode="before")
    @classmethod
    def parse_storage_units(cls, v):
        if v is None or v == "" or (isinstance(v, float) and v != v):
            return None
        if isinstance(v, (int, float)):
            return int(round(v))
        s = str(v).strip().upper()
        tb_match = re.match(r"^(\d+(?:\.\d+)?)\s*TB$", s)
        if tb_match:
            return int(round(float(tb_match.group(1)) * 1024))
        gb_match = re.match(r"^(\d+(?:\.\d+)?)\s*G(?:B)?$", s)
        if gb_match:
            return int(round(float(gb_match.group(1))))
        return int(float(s))

    @field_validator("ram_gb", mode="before")
    @classmethod
    def parse_ram_units(cls, v):
        if v is None or v == "" or (isinstance(v, float) and v != v):
            return None
        if isinstance(v, (int, float)):
            return int(round(v))
        s = str(v).strip().upper()
        gb_match = re.match(r"^(\d+)\s*G(?:B)?$", s)
        if gb_match:
            return int(gb_match.group(1))
        return int(float(s))

    @field_validator("screen_inch", mode="before")
    @classmethod
    def parse_screen_inch(cls, v):
        if v is None or v == "" or (isinstance(v, float) and v != v):
            return None
        if isinstance(v, (int, float)):
            return round(float(v), 1)
        s = str(v).strip().lower().replace('"', "").replace("-inch", "").replace("inch", "").strip()
        return round(float(s), 1)

    @field_validator("color", mode="before")
    @classmethod
    def normalize_color(cls, v):
        if v is None or (isinstance(v, float) and v != v):
            return None
        cleaned = str(v).strip()
        return cleaned.title() if cleaned else None
