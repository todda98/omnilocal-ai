"""Router: Proxy HTTP autenticato e endpoint stato per WorldFin."""
from fastapi import APIRouter, HTTPException, Request, Response
import httpx

import worldfin_connector

router = APIRouter()

_WORLDFIN_FETCH_SHIM = (
    "<script>"
    "(function(){"
    "var P='/worldfin';"
    "var origFetch=window.fetch;"
    "window.fetch=function(input,init){"
    "if(typeof input==='string'&&input.charAt(0)==='/'&&input.indexOf(P+'/')!==0){input=P+input;}"
    "else if(input instanceof Request){try{var u=new URL(input.url);if(u.origin===window.location.origin&&u.pathname.charAt(0)==='/'&&u.pathname.indexOf(P+'/')!==0){input=new Request(P+u.pathname+u.search,input);}}catch(e){}}"
    "return origFetch.call(this,input,init);"
    "};"
    "var origOpen=XMLHttpRequest.prototype.open;"
    "XMLHttpRequest.prototype.open=function(m,u){"
    "if(typeof u==='string'&&u.charAt(0)==='/'&&u.indexOf(P+'/')!==0){u=P+u;}"
    "var args=[].slice.call(arguments);args[1]=u;return origOpen.apply(this,args);"
    "};"
    "})();"
    "</script>"
)


@router.get("/api/integrations/worldfin/overview")
async def api_worldfin_overview():
    return await worldfin_connector.get_worldfin_overview()


@router.api_route("/worldfin", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
@router.api_route("/worldfin/{subpath:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def proxy_worldfin(request: Request, subpath: str = ""):
    target_path = "/" + subpath.lstrip("/") if subpath else "/"
    qs = str(request.url.query or "")
    target_url = f"{worldfin_connector.WORLDFIN_BASE_URL}{target_path}" + (f"?{qs}" if qs else "")
    body = await request.body()
    fwd_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in ("host", "content-length", "connection", "accept-encoding")
    }

    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
            upstream = await client.request(
                method=request.method,
                url=target_url,
                headers=fwd_headers,
                content=body if body else None,
            )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"WorldFin non raggiungibile su {worldfin_connector.WORLDFIN_BASE_URL}: {exc}") from exc

    content = upstream.content
    ctype = (upstream.headers.get("content-type") or "").lower()
    if "text/html" in ctype:
        html_txt = upstream.text
        html_txt = html_txt.replace('href="/', 'href="/worldfin/').replace("href='/", "href='/worldfin/")
        html_txt = html_txt.replace('src="/', 'src="/worldfin/').replace("src='/", "src='/worldfin/")
        html_txt = html_txt.replace('action="/', 'action="/worldfin/').replace("action='/", "action='/worldfin/")
        if "<head>" in html_txt:
            html_txt = html_txt.replace("<head>", f"<head>{_WORLDFIN_FETCH_SHIM}", 1)
        elif "<HEAD>" in html_txt:
            html_txt = html_txt.replace("<HEAD>", f"<HEAD>{_WORLDFIN_FETCH_SHIM}", 1)
        else:
            html_txt = _WORLDFIN_FETCH_SHIM + html_txt
        content = html_txt.encode("utf-8")

    resp_headers = {}
    for k, v in upstream.headers.items():
        lk = k.lower()
        if lk in ("content-length", "content-encoding", "transfer-encoding", "connection", "x-frame-options"):
            continue
        if lk == "location" and v.startswith("/") and not v.startswith("/worldfin/"):
            v = f"/worldfin{v}"
        resp_headers[k] = v
    return Response(content=content, status_code=upstream.status_code, headers=resp_headers, media_type=upstream.headers.get("content-type"))
