from typing import TypeVar, Generic, Optional, Any
from pydantic.generics import GenericModel
from pydantic import BaseModel, Field

T = TypeVar("T")

class SuccessResponse(GenericModel, Generic[T]):
    success: bool = Field(default=True, description="Indicates if the API call was successful")
    data: T = Field(..., description="The response data")

class ErrorDetails(BaseModel):
    code: str = Field(..., description="Error code")
    message: str = Field(..., description="Human readable error message")
    details: Optional[Any] = Field(None, description="Additional error context or validation issues")

class ErrorResponse(BaseModel):
    success: bool = Field(default=False, description="Indicates if the API call was successful")
    error: ErrorDetails = Field(..., description="Error information")
