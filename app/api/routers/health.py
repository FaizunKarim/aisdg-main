from fastapi import APIRouter, Request

router = APIRouter()

@router.get("/", tags=["Health"])
def root():
    return {"status": "ok", "message": "AI SDG Scoring API is running."}


@router.get("/health", tags=["Health"])
def health(request: Request):
    state = request.app.state
    services_ready = all(hasattr(state, k) for k in ["embeddings", "supabase", "supabase_vdb"])
    return {
        "status": "healthy" if services_ready else "degraded",
        "services": {
            "embeddings": "ready" if hasattr(state, "embeddings") else "not_initialized",
            "supabase": "ready" if hasattr(state, "supabase") else "not_initialized",
            "supabase_vdb": "ready" if hasattr(state, "supabase_vdb") else "not_initialized",
        }
    }