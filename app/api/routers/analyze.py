import logging
import uuid

from typing import Optional, Literal
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from app.database import supabase_service
from app.api.dependencies import get_chat_prompt, get_jobs, get_supabase, get_supabase_vdb
from app.services import analysis_service
from app.utils import file_utils
from app.api.schemas.analyze_schema import AnalyzeAcceptedResponse,  HistoryResponse, JobStatusResponse

MAX_FILE_SIZE = 10 * 1024 * 1024

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/analyze", response_model=AnalyzeAcceptedResponse, tags=["Analisis"])
async def analyze_async(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(None, description="File PDF yang akan dianalisis (Max 10MB)"),
    url: Optional[str] = Form(None, description="URL webpage yang akan dianalisis"),
    source: Optional[str] = Form(None),
    doc_type: Optional[str] = Form(None),
    k: int = 10,
    model_name: str = "z-ai/glm-5.1",
    type_api: Literal["gemini", "huggingface", "openai", "qwen", "openrouter"] = "openrouter",
    save_result: bool = True,
    chat_prompt = Depends(get_chat_prompt),
    jobs = Depends(get_jobs),
    supabase = Depends(get_supabase),
    supabase_vdb = Depends(get_supabase_vdb)
):
    """
    Upload file PDF dan masukkan ke antrean analisis secara asinkron.
    Mengembalikan job_id yang bisa dicek melalui GET /analyze/{job_id}.
    """
    if not file and not url:
        raise HTTPException(status_code=400, detail="Harus menyertakan file PDF atau URL.")
    
    if file and url:
        raise HTTPException(status_code=400, detail="Hanyaboleh mengirimkan file PDF ATAU URL, tidak keduanya.")

    tmp_dir = None
    tmp_path = None
    doc_source = source
    type_input = "PDF_document" if file else "webpage"

    if file:
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Hanya file PDF yang diterima.")

        file.file.seek(0, 2)
        file_size = file.file.tell()
        file.file.seek(0)
        
        if file_size > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas maksimal ({MAX_FILE_SIZE / (1024*1024)}MB).")

        tmp_path, tmp_dir = file_utils._save_files(file.file, file.filename)

        doc_source = source or file.filename
    else:
        doc_source = source or url

    llm = analysis_service.get_llm(model_name=model_name, type_api=type_api)
    
    job_id = str(uuid.uuid4())

    background_tasks.add_task(
        analysis_service.process_analysis_task,
        job_id=job_id,
        jobs=jobs,
        tmp_path=tmp_path,
        tmp_dir=tmp_dir,
        doc_source=doc_source,
        type_input=doc_type or type_input,
        url=url,
        supabase_client=supabase,
        supabase_vdb=supabase_vdb,
        llm=llm,
        chat_prompt=chat_prompt,
        k=k,
        save_result=save_result
    )

    return {
        "status": "accepted",
        "job_id": job_id,
        "message": "Dokumen sedang dianalisis di latar belakang. Gunakan job_id untuk mengecek status."
    }


@router.get("/analyze/{job_id}", response_model=JobStatusResponse, tags=["Analisis"])
def get_analysis_status(job_id: str, jobs = Depends(get_jobs)):
    """
    Mengecek status dan mengambil hasil dari analisis dokumen.
    """
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job ID tidak ditemukan.")
    
    return job


@router.get("/history", response_model=HistoryResponse, tags=["Analisis"])
def get_analysis_history(
    supabase_client = Depends(get_supabase)
):
    """
    Mengambil riwayat hasil analisis dari Supabase.
    """
    results = supabase_service.fetch_analysis_results(supabase_client)

    return {"status": "success", "data": results}


