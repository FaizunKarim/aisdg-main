import os
import shutil
import tempfile

from typing import BinaryIO

def _save_files(file: BinaryIO, filename: str) -> tuple[str, str]:
    tmp_dir = tempfile.mkdtemp()
    tmp_path = os.path.join(tmp_dir, filename)
    
    try:
        with open(tmp_path, "wb") as buffer:
            shutil.copyfileobj(file, buffer)
        
        return tmp_path, tmp_dir
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise RuntimeError(f"Failed to save files: {e}")