"""Shared wire format for the local MiniLM inference service."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat

type Vector = Annotated[list[FiniteFloat], Field(min_length=384, max_length=384)]
type InputText = Annotated[str, Field(min_length=1, max_length=65536)]


class VectorRequest(BaseModel):
    input: InputText | Annotated[list[InputText], Field(min_length=1, max_length=100)]
    model: str


class VectorEntry(BaseModel):
    object: Literal["embedding"] = "embedding"
    index: int
    embedding: Vector


class VectorResponse(BaseModel):
    object: Literal["list"] = "list"
    model: str
    data: list[VectorEntry]
