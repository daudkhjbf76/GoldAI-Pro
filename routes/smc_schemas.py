"""Pydantic schemas for SMC routes.

When possible reuse existing MarketStructureEventResponse for outputs and
DetectRequest for inputs to stay consistent with existing API patterns.
"""
from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional

class SMCValidateRequest(BaseModel):
    # index into recent candles to validate an order block
    index: int

    model_config = ConfigDict(from_attributes=True)

class SMCConfirmRequest(BaseModel):
    # index into recent FVGs list used for confirmation
    index: int

    model_config = ConfigDict(from_attributes=True)
