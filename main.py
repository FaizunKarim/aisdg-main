import os
import uvicorn

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import setup_logging
from app.database import supabase_service
from app.infrastructure import prompt_agent
from app.services import analysis_service
from app.api.routers import health, analyze, seed
from app.api.middleware import log_request_middleware

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

setup_logging()

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.embeddings = analysis_service.init_embeddings_with_retry(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        type_run="huggingface_inference"
    )
    app.state.supabase = supabase_service.supabase_init(
        supabase_url=os.getenv("SUPABASE_URL"),
        supabase_service_key=os.getenv("SUPABASE_SERVICE_KEY"),
    )
    app.state.supabase_vdb = supabase_service.supabase_vdb_init(
        supabase=app.state.supabase,
        embeddings=app.state.embeddings
    )
    app.state.chat_prompt = prompt_agent.FULL_CHAT_PROMPT
    app.state.jobs = {}
    yield

app = FastAPI(
    title="AI SDG Scoring API",
    description="Analisis dokumen PDF dan cocokkan dengan indikator SDG menggunakan LLM.",
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(log_request_middleware)

app.include_router(health.router)
app.include_router(analyze.router)
app.include_router(seed.router)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)