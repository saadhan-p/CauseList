from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from app.db import DB_PATH, get_db_stats, query_table

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/db/stats")
def db_stats():
    """Returns database file details, table row counts, and date breakdowns."""
    return get_db_stats()


@router.get("/db/table")
def db_table_data(
    table_name: str = Query("causelist_records"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    hearing_date: Optional[str] = Query(None),
    needs_verification: Optional[bool] = Query(None),
):
    """Paginated raw table viewer for verification."""
    offset = (page - 1) * page_size
    return query_table(
        table_name=table_name,
        limit=page_size,
        offset=offset,
        search=search,
        hearing_date=hearing_date,
        needs_verification=needs_verification,
    )


@router.get("/db/download")
def download_db():
    """Download the raw SQLite database file for offline verification in SQLite tools."""
    if not DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Database file not found.")
    return FileResponse(
        path=DB_PATH,
        filename=DB_PATH.name,
        media_type="application/x-sqlite3",
    )
