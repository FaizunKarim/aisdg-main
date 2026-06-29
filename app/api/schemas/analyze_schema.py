from pydantic import BaseModel
from typing import Optional

class AnalyzeResponse(BaseModel):
    id_request: str
    timestamp: str
    model_name: str
    time_execution: float
    result: dict | list | str | None

class AnalyzeAcceptedResponse(BaseModel):
    status: str
    job_id: str
    message: str

class JobStatusResponse(BaseModel):
    status: str
    result: Optional[AnalyzeResponse] = None
    error: Optional[str] = None

class HistoryItem(BaseModel):
    id_request: str
    timestamp: str
    model_name: str
    time_execution: float
    source: str
    type: str
    result: dict | list | str | None

class HistoryResponse(BaseModel):
    status: str
    data: list[HistoryItem]