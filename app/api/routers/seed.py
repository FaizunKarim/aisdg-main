import logging
import shutil

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.api.dependencies import get_supabase, get_supabase_vdb
from app.services import analysis_service
from app.utils import file_utils


logger = logging.getLogger(__name__)
router = APIRouter()

MAX_FILE_SIZE = 10 * 1024 * 1024

@router.post("/seed", tags=["Knowledge Base"])
async def seed_knowledge(
    file: Optional[UploadFile] = File(None, description="File PDF SDG Methodology (Max 10MB)"),
    url: Optional[str] = Form(None, description="URL webpage SDG Methodology"),
    source: Optional[str] = Form(None),
    page_start: int = Form(0),
    page_end: Optional[int] = Form(None),
    special_pages: Optional[str] = Form(None, description="Halaman spesifik dipisah koma. Cth: '10, 19, 30'"),
    supabase = Depends(get_supabase),
    supabase_vdb = Depends(get_supabase_vdb)
):
    """
    Upload file PDF SDG Methodology dan tambahkan ke vector database Supabase.
    """
    if not file and not url:
        raise HTTPException(status_code=400, detail="Harus menyertakan file PDF atau URL.")
    
    if file and url:
        raise HTTPException(status_code=400, detail="Hanya boleh mengirimkan file PDF ATAU URL, tidak keduanya.")

    parsed_special_pages = []
    if special_pages:
        try:
            parsed_special_pages = [int(p.strip()) for p in special_pages.split(",") if p.strip()]
        except ValueError:
            raise HTTPException(status_code=400, detail="special_pages harus berupa angka yang dipisahkan koma, contoh: '10, 19, 30'")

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
    else:
        doc_source = source or file.filename

    try:
        page_range = [page_start, page_end] if page_end else None

        logger.info("Mulai seeding knowledge: %s", doc_source)

        added_ids = await run_in_threadpool(
            analysis_service.add_sdg_knowledge,
            type_input=type_input,
            url=url,
            path_file=tmp_path,
            source=doc_source,
            supabase_vdb=supabase_vdb,
            page_range=page_range,
            special_page=parsed_special_pages
        )

        logger.info("Seeding selesai: %s (%d chunks)", doc_source, len(added_ids))

        return {
            "status": "ok",
            "source": doc_source,
            "total_chunks_added": len(added_ids),
        }

    except Exception as e:
        logger.exception("Error saat seeding knowledge: %s", str(e))
        raise HTTPException(status_code=500, detail=f"Terjadi error: {str(e)}")

    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
