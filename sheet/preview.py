"""Read-only preview. No model loading or filesystem writes."""
from .compiler import STATE_MAX_BYTES, StateValidationError, decode_json
from .prompt import compile_sheet
HTTP_MAX_BYTES = 3 * STATE_MAX_BYTES

PREVIEW_PATH = '/character_sheet/preview'
LEGACY_PREVIEW_PATH = '/ideogram46_sheet/preview'


def compile_preview_request(body, *, max_resolution):
    if len(body) > HTTP_MAX_BYTES:
        raise StateValidationError('Preview request is too large.', 'request_too_large')
    try:
        text = body.decode('utf-8', errors='strict')
    except UnicodeDecodeError as exc:
        raise StateValidationError('Preview must be valid UTF-8.', 'invalid_utf8') from exc
    envelope = decode_json(text, byte_limit=HTTP_MAX_BYTES)
    if type(envelope) is not dict or 'state_json' not in envelope or set(envelope)-{'state_json', 'use_layout_image', 'style', 'reference_presence', 'prompt_format', 'generation', 'layout_control'}:
        raise StateValidationError('Invalid character sheet preview request.', 'invalid_request')
    return compile_sheet(**envelope, max_resolution=max_resolution)


async def preview(request):
    return await _preview(request, compile_preview_request)


async def _preview(request, compile_request):
    # aiohttp is supplied by ComfyUI; keep it out of the pure compiler's imports.
    from aiohttp import web

    if request.content_length is not None and request.content_length > HTTP_MAX_BYTES:
        return web.json_response({"error": {"code": "request_too_large", "message": f"Preview request exceeds the {HTTP_MAX_BYTES}-byte limit."}}, status=413)
    if request.content_type != "application/json":
        return web.json_response({"error": {"code": "invalid_content_type", "message": "Content-Type must be application/json."}}, status=415)
    body = bytearray()
    # Do not call request.json()/read(): chunked requests need a bounded read too.
    async for chunk in request.content.iter_chunked(4096):
        body.extend(chunk)
        if len(body) > HTTP_MAX_BYTES:
            return web.json_response({"error": {"code": "request_too_large", "message": f"Preview request exceeds the {HTTP_MAX_BYTES}-byte limit."}}, status=413)
    try:
        result = compile_request(bytes(body), max_resolution=8192)
    except StateValidationError as exc:
        status = 413 if exc.code in ("state_too_large", "request_too_large") else 400
        return web.json_response({"error": {"code": exc.code, "message": str(exc)}}, status=status)
    return web.json_response(result)


def register_routes():
    try:
        from server import PromptServer
    except ModuleNotFoundError as exc:
        if exc.name == 'server':
            return False
        raise
    instance = getattr(PromptServer, 'instance', None)
    if instance is None:
        return False
    if not getattr(instance, '_ig46_sheet_route_registered', False):
        instance.routes.post(PREVIEW_PATH)(preview)
        instance.routes.post(LEGACY_PREVIEW_PATH)(preview)
        instance._ig46_sheet_route_registered = True
    return True
