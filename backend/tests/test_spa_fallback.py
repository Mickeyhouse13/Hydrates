"""SPA React route fallback must not disguise invalid asset requests as index.html."""
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from mh100_app.spa import SPAStaticFiles

@pytest.mark.asyncio
async def test_spa_fallback_for_deep_link_only(tmp_path):
    (tmp_path/"index.html").write_text("<title>MH100 SPA</title>")
    app=FastAPI()
    app.mount("/",SPAStaticFiles(directory=str(tmp_path),html=True))
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as client:
        page=await client.get("/experiments")
        assert page.status_code==200 and "MH100 SPA" in page.text
        missing=await client.get("/assets/nonexistent.js")
        assert missing.status_code==404
