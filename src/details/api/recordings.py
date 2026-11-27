"""Library API: /api/recordings (list, get, rename, trash, restore, audio, import)."""
from aiohttp import web

from ..services import library, series
from ..services.pipeline import ON_NEW


def add_recordings_routes(app, settings, pool_key):
    def pool(request):
        return request.app[pool_key]

    def not_found():
        return web.json_response({"error": "recording not found"}, status=404)

    async def list_(request):
        q = request.query.get("q", "").strip()
        return web.json_response(await library.list_items(pool(request), q, request.query.get("trash") == "1",
                                                          request.query.get("series", "").strip()))

    async def get_(request):
        it = await library.get_item(pool(request), request.match_info["id"])
        return web.json_response(it) if it else not_found()

    async def patch(request):
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict) or not ({"title", "series"} & body.keys()):
            return web.json_response({"error": "expected a title and/or a series"}, status=422)
        fields = {}
        if "title" in body:
            fields["title"] = library.clean_title(body["title"])
            if fields["title"] is None:
                return web.json_response({"error": f"title must be 1 to {library.MAX_TITLE} characters"}, status=422)
        if "series" in body:
            try:
                fields["series"] = series.clean_series(body["series"])
            except ValueError as e:
                return web.json_response({"error": str(e)}, status=422)
        it = await library.edit(pool(request), request.match_info["id"], **fields)
        return web.json_response(it) if it else not_found()

    async def carry_over(request):
        out = await series.carry_over(pool(request), request.match_info["id"])
        return web.json_response(out) if out else not_found()

    async def delete(request):
        it = await library.trash(pool(request), request.match_info["id"])
        return web.json_response(it) if it else not_found()

    async def restore(request):
        it = await library.restore(pool(request), request.match_info["id"])
        return web.json_response(it) if it else not_found()

    async def audio(request):
        try:
            found = await library.audio_file(pool(request), settings, request.match_info["id"])
        except PermissionError:
            raise web.HTTPForbidden(text="audio path refused")
        if not found:
            return not_found()
        path, ctype = found
        resp = web.FileResponse(path)   # handles Range: 206 / 416, Accept-Ranges
        resp.content_type = ctype
        return resp

    async def import_(request):
        if not request.content_type.startswith("multipart/"):
            return web.json_response({"error": "expected a multipart/form-data upload"}, status=422)
        try:
            it = await library.import_upload(pool(request), settings, await request.multipart(), request.content_length)
        except library.ImportError_ as e:
            return web.json_response({"error": e.message}, status=e.status)
        if ON_NEW in request.app:      # [pipeline] on_new
            await request.app[ON_NEW](it["id"])
        return web.json_response(it, status=201)

    app.router.add_get("/api/recordings", list_)
    app.router.add_post("/api/recordings/import", import_)
    app.router.add_get("/api/recordings/{id}", get_)
    app.router.add_patch("/api/recordings/{id}", patch)
    app.router.add_get("/api/recordings/{id}/carry-over", carry_over)
    app.router.add_delete("/api/recordings/{id}", delete)
    app.router.add_post("/api/recordings/{id}/restore", restore)
    app.router.add_get("/api/recordings/{id}/audio", audio)
