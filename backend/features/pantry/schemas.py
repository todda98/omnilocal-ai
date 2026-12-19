"""Schemi Pydantic per la Dispensa."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class PantryItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = "Altro"
    quantity: float = Field(default=1, ge=0)
    unit: str = "pz"
    min_threshold: float = Field(default=0, ge=0)
    expires_on: str = ""
    note: str = ""
    location: str = ""


class PantryItemPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    category: Optional[str] = None
    quantity: Optional[float] = Field(default=None, ge=0)
    unit: Optional[str] = None
    min_threshold: Optional[float] = Field(default=None, ge=0)
    expires_on: Optional[str] = None
    note: Optional[str] = None
    location: Optional[str] = None


class ConsumeRequest(BaseModel):
    quantity: float = Field(gt=0)
    unit: str = ""
    note: str = ""
    # La UI conferma esplicitamente col click; gli agenti devono passare True solo dopo l'ok utente.
    confirmed: bool = True


class DraftRequest(BaseModel):
    """Bozza di modifica scorta: anteprima senza scrivere, poi conferma esplicita."""
    kind: str = Field(pattern="^(add|consume|update)$")
    item_id: str = ""
    name: str = ""
    quantity: Optional[float] = Field(default=None, ge=0)
    unit: str = ""
    category: str = ""
    min_threshold: Optional[float] = Field(default=None, ge=0)
    expires_on: str = ""
    location: str = ""
    note: str = ""
    confirmed: bool = False


class ImportTextRequest(BaseModel):
    """Comando vocale/testo da cui estrarre articoli da aggiungere (solo bozza)."""
    text: str = Field(min_length=1, max_length=2000)


class ImportPhotoRequest(BaseModel):
    """Foto (data URL base64) da cui estrarre articoli (solo bozza)."""
    image_data_url: str = Field(min_length=32)
    hint: str = ""


class ImportConfirmItem(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(default=1, gt=0)
    unit: str = "pz"
    category: str = "Altro"
    min_threshold: float = Field(default=0, ge=0)
    expires_on: str = ""
    location: str = ""
    note: str = ""


class ImportConfirmRequest(BaseModel):
    """Conferma esplicita delle bozze estratte da foto/voce."""
    items: list[ImportConfirmItem]
    source: str = "photo"
    confirmed: bool = False


class ShoppingItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(default=1, ge=0)
    unit: str = "pz"
    category: str = "Altro"
    note: str = ""
    source: str = "manual"


class ShoppingItemPatch(BaseModel):
    name: Optional[str] = None
    quantity: Optional[float] = Field(default=None, ge=0)
    unit: Optional[str] = None
    category: Optional[str] = None
    note: Optional[str] = None
    checked: Optional[bool] = None
