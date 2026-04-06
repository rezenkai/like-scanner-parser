from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
import logging

# DI dependencies
from .dependencies import get_savee_driver, get_cosmos_driver

# assuming schemas.py and models.py are in the same package
from . import schemas

from like_scanner.core.models import SessionTracker
from like_scanner.core.entities import ScanResult
from like_scanner.infra.drivers.savee_driver import perform_savee_login
from like_scanner.infra.drivers.cosmos_driver import perform_cosmos_login

# Configure logger for this module
logger = logging.getLogger("like_scanner.routes")
logger.setLevel(logging.INFO)

if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter("%(asctime)s ▶ %(levelname)s ▶ %(message)s"))
    logger.addHandler(handler)

router = APIRouter()

# ── Auth Routes ──

@router.get("/health", response_class=JSONResponse)
async def health():
    return JSONResponse(content={"status": "ok"})

@router.post("/parse-savee-auth", response_class=JSONResponse)
def parse_savee_auth(savee_driver=Depends(get_savee_driver)):
    try:
        logger.info("▶ Starting Savee authentication…")
        if not perform_savee_login(savee_driver):
            raise RuntimeError("Savee login failed")
        logger.info("▶ Savee authentication successful.")
        return JSONResponse(content={"status": "success"})
    except Exception as exc:
        logger.error("Savee authentication failed: %s", exc, exc_info=True)
        raise HTTPException(500, str(exc))

@router.post("/parse-cosmos-auth", response_class=JSONResponse)
def parse_cosmos_auth(cosmos_driver=Depends(get_cosmos_driver)):
    try:
        logger.info("▶ Starting Cosmos authentication…")
        if not perform_cosmos_login(cosmos_driver):
            raise RuntimeError("Cosmos login failed")
        logger.info("▶ Cosmos authentication successful.")
        return JSONResponse(content={"status": "success"})
    except Exception as exc:
        logger.error("Cosmos authentication failed: %s", exc, exc_info=True)
        raise HTTPException(500, str(exc))

# ── Parse Routes ──

@router.post("/parse-savee-continue", response_class=JSONResponse)
def parse_savee_continue(
    request: schemas.SaveeContinueRequest,
    savee_driver=Depends(get_savee_driver),
):
    try:
        logger.info("Continuing Savee parsing operation..")
        session_tracker = SessionTracker(
            driver=savee_driver,
            profile_url=request.profile_url,
            next_index=request.next_index
        )
        scan_result: ScanResult = session_tracker.continue_parse()
        from fastapi.encoders import jsonable_encoder
        return JSONResponse(content=jsonable_encoder(scan_result))
    except Exception as exc:
        logger.error("Error during Savee parse continuation: %s", exc, exc_info=True)
        raise HTTPException(500, str(exc))

@router.post("/parse-cosmos-continue", response_class=JSONResponse)
def parse_cosmos_continue(
    request: schemas.CosmosContinueRequest,
    cosmos_driver=Depends(get_cosmos_driver),
):
    try:
        logger.info("▶ Continuing Cosmos parsing operation…")
        session_tracker = SessionTracker(
            driver=cosmos_driver,
            profile_url=request.profile_url,
            next_index=request.next_index
        )
        scan_result: ScanResult = session_tracker.continue_parse()
        from fastapi.encoders import jsonable_encoder
        return JSONResponse(content=jsonable_encoder(scan_result))
    except Exception as exc:
        logger.error("Error during Cosmos parse continuation: %s", exc, exc_info=True)
        raise HTTPException(500, str(exc))