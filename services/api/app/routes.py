"""Only B.1/B.2 public operations from the user-confirmed contract revision."""
from typing import Annotated
from fastapi import APIRouter, Depends, Path, Response
from fastapi.responses import RedirectResponse
from .schemas import CreateLink, LinkResponse
from .dependencies import get_service

router = APIRouter()
CodePath = Annotated[str, Path(pattern=r"^[A-Za-z0-9]{8}$", min_length=8, max_length=8)]

@router.post("/api/v1/links", status_code=201, response_model=LinkResponse)
async def create_link(body: CreateLink, response: Response, service=Depends(get_service)):
    link = await service.create(body.original_url)
    response.headers["Location"] = service.settings.public_base_url+"/api/v1/links/"+link.code
    return service.response(link)

@router.get("/api/v1/links/{code:path}", response_model=LinkResponse)
async def get_link(code: CodePath, service=Depends(get_service)):
    return service.response(await service.get(code))

@router.get("/r/{code:path}", status_code=302)
async def redirect_link(code: CodePath, service=Depends(get_service)):
    link = await service.redirect(code)
    return RedirectResponse(link.original_url, status_code=302, headers={"Cache-Control":"no-store"})
