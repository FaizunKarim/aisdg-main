import functools
import logging
import shutil
import time
import uuid

from datetime import datetime
from langchain_community.vectorstores import SupabaseVectorStore

from app.core import input_doc, retrieval
from app.database import supabase_service, vdb_utils
from app.infrastructure import embedding_service, llm_agent_service
from app.utils import text_processing

logger = logging.getLogger(__name__)

@functools.lru_cache(maxsize=8)
def get_llm(model_name: str, type_api: str):
    """Cache LLM per kombinasi model_name + type_api agar tidak diinisiasi ulang tiap request."""
    logger.info("Inisiasi LLM baru: %s (%s)", model_name, type_api)
    return llm_agent_service.model_init(model_name=model_name, type_api=type_api)

def init_embeddings_with_retry(model_name, type_run, max_retries=3, delay_sec=15):
    for attempt in range(1, max_retries + 1):
        try:
            logger.info("Inisiasi embedding, percobaan ke-%d...", attempt)
            emb = embedding_service.embedding_init(model_name=model_name, type_run=type_run)
            emb.embed_query("test")
            logger.info("Embedding berhasil diinisiasi.")
            return emb
        except Exception as e:
            logger.warning("Gagal inisiasi embedding (percobaan %d): %s", attempt, str(e))
            if attempt < max_retries:
                logger.info("Menunggu %ds sebelum retry...", delay_sec)
                time.sleep(delay_sec)
            else:
                logger.error("Semua percobaan inisiasi embedding gagal.")
                raise

def analyze_document(
        path_file: str,
        source: str,
        type_input: str,
        url: str,
        supabase_client,
        supabase_vdb: SupabaseVectorStore,
        llm,
        chat_prompt,
        k: int = 10,
        save_result: bool = True,
) -> dict:
    logger.debug("[START] : Analyzing document")
    
    llm_dump = llm.model_dump()
    model_name = llm_dump.get("model_name") or llm_dump.get("model") or llm_dump.get("name") or "unknown_model"

    id_request = str(uuid.uuid4())
    timestamp = datetime.now().isoformat()
    start_time = time.time()

    extraction_result = input_doc.input_document(type_input=type_input, path_file=path_file, url=url, source=source)
    if isinstance(extraction_result, dict):
        retrieval_result = retrieval.metadata_retrival_SDG(
            metadata_article=extraction_result,
            vdb=supabase_vdb,
            k=k
        )
    elif isinstance(extraction_result, list):
        retrieval_result = retrieval.chunks_retrieval_SDG(
            documents=extraction_result,
            vdb=supabase_vdb,
            k=k
        )
    else:
        raise ValueError("Hasil ekstraksi dokumen tidak valid.")

    prompt_value = chat_prompt.format_prompt(text=retrieval_result)
    full_prompt = prompt_value.to_string()

    logger.info("Send prompt to LLM")
    llm_output = None
    llm_execution_status = False
    
    try:
        logger.debug("[START] : LLM Agent Analyzing (total chars in prompt:%s)", len(full_prompt))
        llm_output = llm.invoke(prompt_value)
        logger.debug("[END] : LLM Agent Analyzing")
        llm_execution_status = True
    except Exception as e:
        logger.error("Terjadi error pada LLM\n\n%s", e)

    if llm_execution_status:
        final_result = text_processing.repair_llm_json(llm_output.content)
    else:
        final_result = None

    time_execution = time.time() - start_time

    json_result = {
        "id_request": id_request,
        "timestamp": timestamp,
        "model_name": model_name,
        "time_execution": time_execution,
        "input_model": full_prompt,
        "output_model": llm_output.model_dump() if llm_execution_status else None,
        "result": final_result
    }

    if save_result and llm_execution_status:
        # folder = Path(SAVE_PATH)
        # folder.mkdir(parents=True, exist_ok=True)
        # safe_source = Path(source).stem
        # safe_timestamp = timestamp.replace(":", "-")
        # filename = f"result_{safe_source}_{safe_timestamp}.json"
        # file_path = folder / filename
        # with open(file_path, "w", encoding="utf-8") as f:
        #     json.dump(json_result, f, indent=4, ensure_ascii=False)
        # logger.info("Hasil disimpan ke: %s", file_path)

        db_data = {
            "id_request": json_result["id_request"],
            "timestamp": json_result["timestamp"],
            "model_name": json_result["model_name"],
            "time_execution": json_result["time_execution"],
            "source": source,
            "type": type_input,
            "result": json_result["result"],
            # "input_model": json_result["input_model"],
            # "output_model": json_result["output_model"]
        }
        
        supabase_service.insert_analysis_result(supabase_client, db_data, table_name="analysis_results")
        logger.info(f"Hasil analisis berhasil dimasukkan ke database Supabase (ID Request: {id_request})")

    logger.debug("[END] : Analyzing document")
    return json_result

def process_analysis_task(
        jobs: dict,
        job_id: str, 
        tmp_path: str, 
        tmp_dir: str, 
        doc_source: str,
        type_input: str,
        url: str, 
        supabase_client,
        supabase_vdb, 
        llm, 
        chat_prompt, 
        k: int, 
        save_result: bool
):
    """Fungsi yang berjalan di background untuk memproses dokumen."""
    jobs[job_id] = {"status": "processing", "result": None, "error": None}
    
    try:
        logger.info(f"Memulai job {job_id} untuk dokumen: {doc_source}")
        result = analyze_document(
            path_file=tmp_path,
            source=doc_source,
            type_input=type_input,
            url=url,
            supabase_client=supabase_client,
            supabase_vdb=supabase_vdb,
            llm=llm,
            chat_prompt=chat_prompt,
            k=k,
            save_result=save_result,
        )
        jobs[job_id] = {"status": "completed", "result": result, "error": None}
        logger.info(f"Job {job_id} selesai (%.2fs)", result["time_execution"])

    except Exception as e:
        logger.exception(f"Error pada job {job_id}: {str(e)}")
        jobs[job_id] = {"status": "failed", "result": None, "error": str(e)}

    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)

def add_sdg_knowledge(
        path_file: str,
        source: str,
        type_input: str,
        url: str,
        supabase_vdb: SupabaseVectorStore,
        page_range: list[int] = None,
        special_page: list[int] = None
):
    if special_page is None:
        special_page = []

    logger.debug(f"[START] : Adding SDG Knowledge (input_param: path_file={path_file}, source={source})")
    start_time = time.time()
    extraction_result = input_doc.input_document(
        type_input=type_input,
        path_file=path_file,
        url=url,
        source=source,
        type_doc="sdg_knowledge",
        page_range=page_range,
        special_page=special_page
    )
    added_data_ids = vdb_utils.add_data_to_vdb(
        vdb=supabase_vdb,
        documents=extraction_result
    )
    logger.debug("[END] : Adding SDG Knowledge (elapsed: %.2fs)", time.time() - start_time)
    return added_data_ids