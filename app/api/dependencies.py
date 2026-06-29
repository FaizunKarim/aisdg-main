from fastapi import Request

def get_chat_prompt(request: Request):
    return request.app.state.chat_prompt

def get_jobs(request: Request):
    return request.app.state.jobs

def get_supabase(request: Request):
    return request.app.state.supabase

def get_supabase_vdb(request: Request):
    return request.app.state.supabase_vdb
