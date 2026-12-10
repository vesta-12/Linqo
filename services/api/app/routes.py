"""B.1–B.3 business operations from the user-confirmed contract revision."""
from typing import Annotated
from fastapi import APIRouter, Depends, Path, Response, Header, Query, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from .schemas import CreateLink, LinkResponse
from .dependencies import get_service, get_report_service
from .report_schemas import Analytics, ReportRequest, ReportAccepted, ReportJob
from .schemas import UUID4

from .json_route import ContractJSONRoute

from .pagination import Limit, LinkPage, ReportPage

router = APIRouter(route_class=ContractJSONRoute)
CodePath = Annotated[str, Path(pattern=r"^[A-Za-z0-9]{8}$", min_length=8, max_length=8)]

@router.post("/api/v1/links", status_code=201, response_model=LinkResponse)
async def create_link(body: CreateLink, response: Response, service=Depends(get_service)):
    link = await service.create(body.original_url)
    response.headers["Location"] = service.settings.public_base_url+"/api/v1/links/"+link.code
    return service.response(link)

@router.get('/api/v1/links', response_model=LinkPage)
async def list_links(limit: Annotated[Limit, Query()] = 20, cursor: Annotated[str | None, Query(max_length=512)] = None, service=Depends(get_service)):
    return await service.list(limit,cursor)

@router.get('/api/v1/reports', response_model=ReportPage)
async def list_reports(limit: Annotated[Limit, Query()] = 20, cursor: Annotated[str | None, Query(max_length=512)] = None,
        code: Annotated[str | None, Query(pattern=r'^[A-Za-z0-9]{8}$',min_length=8,max_length=8)] = None, service=Depends(get_report_service)):
    return await service.list(limit,cursor,code)

@router.get('/healthz')
async def liveness(request: Request):
    return {'status':'alive','served_by':request.app.state.settings.instance_id}

@router.get('/readyz')
async def readiness(request: Request, response: Response):
    result = await request.app.state.probes.readiness()
    response.status_code = 200 if result['status']=='ready' else 503
    response.headers['Cache-Control'] = 'no-store'
    return result

# Specific subresources precede validated malformed-code catch-alls.
@router.get("/api/v1/links/{code:path}/analytics", response_model=Analytics)
async def get_analytics(code: CodePath, service=Depends(get_report_service)):
    return await service.analytics(code)

@router.post("/api/v1/links/{code:path}/reports", status_code=202, response_model=ReportAccepted)
async def create_report(code: CodePath, body: ReportRequest, response: Response,
        idempotency_key: Annotated[UUID4, Header(alias="Idempotency-Key")], service=Depends(get_report_service)):
    receipt = await service.create(code, body.format, idempotency_key)
    response.headers["Location"] = receipt["status_url"]
    response.headers["Cache-Control"] = "no-store"
    return receipt

@router.get("/api/v1/reports/{job_id:path}/download")
async def download_report(job_id: UUID4, service=Depends(get_report_service)):
    body = await service.download(job_id)
    async def chunks():
        for start in range(0, len(body), 65536):
            yield body[start:start+65536]
    return StreamingResponse(chunks(), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="linqo-report-{job_id}.csv"',
        "Content-Length": str(len(body)), "Cache-Control": "no-store"})

@router.get("/api/v1/reports/{job_id:path}", response_model=ReportJob)
async def get_report(job_id: UUID4, service=Depends(get_report_service)):
    return await service.status(job_id)

@router.get("/api/v1/links/{code:path}", response_model=LinkResponse)
async def get_link(code: CodePath, service=Depends(get_service)):
    return service.response(await service.get(code))

@router.get("/r/{code:path}", status_code=302)
async def redirect_link(code: CodePath, service=Depends(get_service)):
    link = await service.redirect(code)
    return RedirectResponse(link.original_url, status_code=302, headers={"Cache-Control":"no-store"})
