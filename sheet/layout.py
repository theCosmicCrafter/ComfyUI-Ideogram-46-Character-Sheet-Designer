"""Local layout geometry derived from Character Sheet Designer 1.5.5."""
import json
from math import inf, sqrt
from .compiler import DEFAULT_MAX_RESOLUTION, StateValidationError, decode_json
from .guide_13 import derive_guide_geometry, tighten_guide_layout, fit_auto_body_height, _contained_size
from .layout_13 import compute_semantic_layout
from .view_catalog_13 import PORTRAIT_IDS, VIEW_IDS, CLOTHING_IDS, PRESETS, BODY_IDS, EXPRESSION_DESCRIPTIONS
from .state_13 import effective_views, parse_reference13_state, serialize_reference13_state

STYLE_PROMPTS = {
    "none": "",
    "anime": "Apply anime-style linework and cel shading.",
    "photo": "Apply photographic rendering with realistic surface shading.",
    "realistic_painting": "Apply realistic painted rendering.",
    "semi_realistic_anime": "Apply anime-style linework with softly modeled shading.",
    "oil_painting": "Apply oil-painted brushwork to the character rendering.",
    "watercolor": "Apply watercolor pigment shading while retaining clear character contours.",
    "gouache": "Apply opaque gouache-style color fills and brushwork.",
    "colored_pencil": "Apply colored-pencil strokes and shading.",
    "3d": "Apply three-dimensional rendered surface shading.",
}

LONG_EDGES = {'long_2k': 2048, 'long_4k': 4096}
RESOLUTION_PROFILES = ('current', 'high', *LONG_EDGES, 'max_8mp', 'max_16mp')
EIGHT_MP = 8_000_000
MAX_AUTO_PIXELS = 16_000_000


def _standard_five_view_guide(layout, state):
    """Trade a little portrait width for full-body space and leave room above the head."""
    canvas_width, _ = layout['canvas']
    panels = sorted(layout['panels'], key=lambda panel: panel['rect'][0])
    extra = round(min(panel['rect'][2] for panel in panels if panel['id'] in BODY_IDS) * canvas_width * 0.06)
    guide_panels = []
    shift = 0
    for panel in panels:
        x, y, width, height = panel['rect']
        change = extra if panel['id'] in BODY_IDS else -extra * 1.5
        guide_panels.append({**panel, 'rect': [x + shift / canvas_width, y, width + change / canvas_width, height]})
        shift += change
    geometry = derive_guide_geometry({**layout, 'panels': guide_panels}, state, compact=True)
    for panel in geometry['panels']:
        if panel['id'] in BODY_IDS:
            left, top, right, bottom = panel['bounds']
            _, _, width, height = panel['rect']
            panel_height = bottom - top
            y = top + round(panel_height * 0.105)
            fit_height = min(height, bottom - round(panel_height * 0.035) - y)
            fit_width = round(width * fit_height / height)
            panel['rect'] = [(left + right - fit_width) // 2, y, fit_width, fit_height]
    return geometry


def _apply_resolution(result, profile):
    if profile == 'current' or result['state']['size']['mode'] != 'auto':
        return

    width, height = result['width'], result['height']
    pixels = width * height
    limit = MAX_AUTO_PIXELS if profile == 'max_16mp' else EIGHT_MP
    target = limit
    if profile == 'high' and pixels < limit:
        target = 2 * pixels if 2 * pixels < limit else (pixels + limit) // 2
    edge_limit = result['max_resolution'] // 32 * 32
    if profile in LONG_EDGES:
        # Use the sheet's long edge, independent of orientation or panel count.
        edge = LONG_EDGES[profile]
        if edge > edge_limit:
            raise StateValidationError('Long edge exceeds the output limit.', 'size_limit')
        scale = edge / max(width, height)
        out_width, out_height = (max(256, round(side * scale / 32) * 32) for side in (width, height))
        limit = 4096**2
    else:
        scale = min(sqrt(target / pixels), edge_limit / max(width, height))
        out_width, out_height = (max(32, int(side * scale / 32) * 32) for side in (width, height))
    # The 32 px minimum can overshoot the area for unusually thin canvases.
    if out_width * out_height > limit:
        if out_width > out_height:
            out_width = limit // (out_height * 32) * 32
        else:
            out_height = limit // (out_width * 32) * 32

    canvas = [out_width, out_height]
    result['layout']['canvas'] = result['semantic_layout']['canvas'] = canvas
    geometry = result['guide_geometry']
    geometry['canvas'] = canvas
    sx, sy = out_width / width, out_height / height
    for panel in geometry['panels']:
        left, top, right, bottom = panel['bounds']
        panel['bounds'] = [round(left * sx), round(top * sy), round(right * sx), round(bottom * sy)]
        x, y, w, h = panel['rect']
        left, top, right, bottom = round(x * sx), round(y * sy), round((x + w) * sx), round((y + h) * sy)
        panel['rect'] = [left, top, max(1, right - left), max(1, bottom - top)]

    pixels = out_width * out_height
    result.update(width=out_width, height=out_height, pixel_count=pixels, megapixels=pixels / 1_000_000)


HEAD_SIX_PANELS = (
    ('face_front', 'upper-left', 'a front-facing portrait'),
    ('face_right', 'upper-center', 'a strict side profile with the face pointing toward the left edge of that panel'),
    ('face_3q_right', 'upper-right', 'a three-quarter portrait angled toward the left edge of that panel'),
    ('face_left', 'lower-left', 'a strict side profile with the face pointing toward the right edge of that panel'),
    ('face_3q_left', 'lower-center', 'a three-quarter portrait angled toward the right edge of that panel'),
    ('face_back', 'lower-right', 'the head viewed directly from behind'),
)
def _head_six_guide(layout, state):
    rects = {}
    for index, (view, _, _) in enumerate(HEAD_SIX_PANELS):
        row, column = divmod(index, 3)
        rects[view] = [(column + .045) / 3, (row + .065) / 2, .91 / 3, .89 / 2]
    for panel in layout['panels']:
        panel['rect'] = rects[panel['id']]
    geometry = derive_guide_geometry(layout, state, compact=True)
    geometry['frame_width'] = 0
    if state['clothing_type'] == 'none':
        geometry['panel_fill'] = '#f2f2f2'
    return geometry


EXTRA_INPUTS = ('reference_image_1', 'reference_image_2', 'reference_image_3')


def plan_layout(state_json, *, use_layout_image=False, style='none', max_resolution=DEFAULT_MAX_RESOLUTION,
                reference_presence=None):
    max_resolution = min(max_resolution, 8192)
    saved = decode_json(state_json)
    profile = None
    short_skirt = isinstance(saved, dict) and saved.get('schema_version') == 3 and saved.get('clothing_type') == 'short_skirt'
    if short_skirt:
        # The shared layout compiler uses the same geometry as Skirt / robe.
        saved['clothing_type'] = 'skirt_robe'
    if isinstance(saved, dict) and 'resolution_profile' in saved:
        profile = saved.pop('resolution_profile')
        if saved.get('schema_version') != 3 or profile not in RESOLUTION_PROFILES:
            raise StateValidationError('Unknown output resolution profile.', 'invalid_resolution_profile')
    if profile is not None or short_skirt:
        state_json = json.dumps(saved, ensure_ascii=False, separators=(',', ':'))
    if type(use_layout_image) is not bool:
        raise StateValidationError('use_layout_image must be boolean.', 'invalid_request')
    if type(style) is not str or style not in STYLE_PROMPTS:
        raise StateValidationError('Unknown rendering style.', 'invalid_style')
    if reference_presence is None:
        reference_presence = {}
    if (type(reference_presence) is not dict or set(reference_presence) - set(EXTRA_INPUTS)
            or any(type(value) is not bool for value in reference_presence.values())):
        raise StateValidationError('Invalid reference presence.', 'invalid_request')
    saved = parse_reference13_state(state_json, max_resolution=max_resolution, allow_view_prompts=True,
                                    allow_no_clothing=True)
    saved["clothing_mode"] = "garment"
    if saved.get('expression_sheet'):
        state = {**saved, 'views': list(PORTRAIT_IDS), 'clothing_type': 'reference', 'part_prompts': {}, 'view_prompts': {}}
    else:
        state = {**saved, 'views': effective_views(saved)}
    natural = state['clothing_type'] == 'none'
    roles = state.get('reference_roles', {})
    if natural:
        for index, name in enumerate(EXTRA_INPUTS, start=1):
            if reference_presence.get(name) and roles.get(name) in ('clothing', 'clothing_front', 'clothing_back'):
                raise StateValidationError(f'Extra reference {index} has a clothing role. Disconnect it or change its role to use No clothing.',
                                           'no_clothing_reference_conflict')
    seven = {'face_front', 'face_left', 'body_front', 'body_left', 'body_back', 'hands', 'feet'}
    # The intermediate canvas is coordinate data only. Scaled profiles
    # apply the device limit when selecting the actual output dimensions.
    scaled = state['size']['mode'] == 'auto' and profile not in (None, 'current')
    layout = compute_semantic_layout(state, max_resolution=inf if scaled else max_resolution,
                                     separate_details=set(state['views']) == seven)
    layout = tighten_guide_layout(layout)
    if state["size"]["mode"] == "auto":
        layout = fit_auto_body_height(layout, state["size"]["body_height"])
    geometry = derive_guide_geometry(layout, state, compact=True)
    for panel in geometry["panels"]:
        if panel["id"].startswith("clothing_"):
            panel.update(blank=False, source=panel["id"] + "_garment.png", crop=[0, 0, 320, 500])
            left, top, right, bottom = panel["bounds"]
            w, h = _contained_size((320, 500), (right-left-2, bottom-top-2))
            panel["rect"] = [left+(right-left-w)//2, top+(bottom-top-h)//2, w, h]
    width, height = layout['canvas']
    result = dict(state=saved, layout=layout, semantic_layout=layout, width=width, height=height,
                  guide_geometry=geometry, guide_enabled=use_layout_image, max_resolution=max_resolution,
                  reference_numbering_provisional=True, pixel_count=width*height, megapixels=width*height/1e6)
    views = state['views']
    if not saved.get('expression_sheet') and not natural and result['guide_enabled'] and state['size']['mode'] == 'auto' and set(state['views']) == set(PRESETS['five']):
        result['guide_geometry'] = _standard_five_view_guide(result['semantic_layout'], state)
    if short_skirt:
        saved['clothing_type'] = 'short_skirt'
    if profile is not None:
        saved['resolution_profile'] = profile
        _apply_resolution(result, profile)
    if set(views) == set(PORTRAIT_IDS):
        geometry = _head_six_guide(layout, state)
        result['guide_geometry'] = geometry
        if saved.get('expression_sheet'):
            order = {view: i for i, (view, _, _) in enumerate(HEAD_SIX_PANELS)}
            for panels in (layout['panels'], geometry['panels']):
                panels.sort(key=lambda p: order[p['id']])
                for panel, view in zip(panels, EXPRESSION_DESCRIPTIONS):
                    panel.update(id=view, blank=True, view='front portrait', content=EXPRESSION_DESCRIPTIONS[view])
            geometry['panel_fill'] = '#f2f2f2'
    geometry = result['guide_geometry']
    geometry['frame_width'] = 0
    if use_layout_image:
        for panel in layout['panels']:
            left, top, right, bottom = next(p['bounds'] for p in geometry['panels'] if p['id'] == panel['id'])
            panel['rect'] = [left/result['width'], top/result['height'],
                             (right-left)/result['width'], (bottom-top)/result['height']]
    w, h = result['width'], result['height']
    if max(w, h) > max_resolution:
        raise StateValidationError('Output exceeds the ComfyUI resolution limit.', 'size_limit')
    if min(w,h) < 256 or max(w,h) > 6*min(w,h) or w*h > 4096**2 or max(w,h) > 8192:
        raise StateValidationError('Use 256–8192 px per side, at most 16,777,216 pixels and 6:1.', 'ideogram_size')
    result.update(state_json=serialize_reference13_state(saved), experimental=w*h > EIGHT_MP)
    return result
