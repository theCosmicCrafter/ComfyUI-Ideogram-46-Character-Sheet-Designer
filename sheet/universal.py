"""Backend-independent character-sheet planning utilities.

The Ideogram renderer in node.py owns model-specific sampling. This module only
compiles sheet geometry, prompts and guide assets, so its outputs can be wired
into any ComfyUI backend or an external image-generation pipeline.
"""
import json

from PIL import Image, ImageDraw

from .guide_13 import render_reference13_guide
from .layout import STYLE_PROMPTS, EXTRA_INPUTS
from .defaults import DEFAULT
from .prompt import FORMATS, MODES, LAYOUT_CONTROLS, compile_sheet


def _json_copy(value):
    return json.loads(json.dumps(value, ensure_ascii=False))


def build_manifest(result):
    """Return a stable, JSON-serializable render plan for non-Ideogram backends."""
    jobs = []
    for index, job in enumerate(result['jobs']):
        entry = {
            'index': index,
            'rect': job['rect'],
            'width': job['width'],
            'height': job['height'],
            'views': job['views'],
            'reference_plan': job['reference_plan'],
            'prompt': job['prompt'],
        }
        if 'guide_canvas' in job:
            entry['guide_canvas'] = job['guide_canvas']
        if 'center_panels' in job:
            entry['center_panels'] = job['center_panels']
        jobs.append(entry)
    return {
        'schema': 'universal-character-sheet-plan/v1',
        'width': result['width'],
        'height': result['height'],
        'pixel_count': result['pixel_count'],
        'megapixels': result['megapixels'],
        'generation': result['resolved_generation'],
        'guide_enabled': result['guide_enabled'],
        'panels': _json_copy(result['guide_geometry']['panels']),
        'view_prompts': _json_copy(result['view_prompts']),
        'references': _json_copy(result['reference_plan']),
        'jobs': jobs,
    }


def render_panel_mask(result):
    """Render white panel bounds on black for masking, inpainting or compositing."""
    width, height = result['width'], result['height']
    mask = Image.new('RGB', (width, height), 'black')
    draw = ImageDraw.Draw(mask)
    for panel in result['guide_geometry']['panels']:
        left, top, right, bottom = panel['bounds']
        draw.rectangle((left, top, max(left, right - 1), max(top, bottom - 1)), fill='white')
    return mask


def _image_output(image):
    import numpy as np
    import torch

    pixels = np.asarray(image.convert('RGB'), dtype=np.float32) / 255.0
    return torch.from_numpy(pixels).unsqueeze(0)


def _mask_output(image):
    import numpy as np
    import torch

    pixels = np.asarray(image.convert('L'), dtype=np.float32) / 255.0
    return torch.from_numpy(pixels).unsqueeze(0)


class UniversalCharacterSheetPlanner:
    CATEGORY = 'image/Character Sheet'
    FUNCTION = 'plan'
    RETURN_TYPES = ('IMAGE', 'MASK', 'STRING', 'STRING', 'INT', 'INT', 'INT', 'IMAGE')
    RETURN_NAMES = ('guide_image', 'panel_mask', 'prompt', 'manifest_json', 'width', 'height', 'job_count', 'character_image')
    DESCRIPTION = ('Backend-independent sheet planner. Connect the same references to your chosen '
                   'SDXL, Flux, Qwen, Ideogram or external workflow; use manifest_json for per-region prompts.')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'character_image': ('IMAGE',),
            'state_json': ('STRING', {'default': DEFAULT, 'multiline': True, 'dynamicPrompts': False}),
            'generation': (list(MODES), {'default': 'Auto', 'tooltip': 'Choose how the sheet is divided into independent render jobs.'}),
            'prompt_format': (list(FORMATS), {'default': 'Natural language', 'tooltip': 'Natural language is backend-neutral. JSON formats preserve the structured editing instructions.'}),
            'use_layout_image': ('BOOLEAN', {'default': False}),
            'style': (list(STYLE_PROMPTS),),
            'layout_control': (list(LAYOUT_CONTROLS), {'tooltip': 'Match the Ideogram node, or force the layout-policy choice with Auto/Manual.'}),
        }, 'optional': {name: ('IMAGE',) for name in EXTRA_INPUTS}}

    def plan(self, character_image, state_json, generation, prompt_format, use_layout_image, style,
             layout_control=LAYOUT_CONTROLS[0], **extras):
        presence = {name: extras.get(name) is not None for name in EXTRA_INPUTS}
        result = compile_sheet(state_json, generation=generation, layout_control=layout_control,
                               prompt_format=prompt_format, use_layout_image=use_layout_image,
                               style=style, reference_presence=presence)
        guide = render_reference13_guide(result['guide_geometry'], result['layout'])
        manifest = build_manifest(result)
        return (_image_output(guide), _mask_output(render_panel_mask(result)), result['prompt'],
                json.dumps(manifest, ensure_ascii=False, separators=(',', ':')), result['width'], result['height'],
                len(result['jobs']), character_image)


class UniversalCharacterSheetJob:
    CATEGORY = 'image/Character Sheet'
    FUNCTION = 'select'
    RETURN_TYPES = ('STRING', 'INT', 'INT', 'INT', 'INT', 'INT', 'INT', 'STRING')
    RETURN_NAMES = ('prompt', 'x', 'y', 'region_width', 'region_height', 'sample_width', 'sample_height', 'views_json')
    DESCRIPTION = 'Select one render job from a Universal Character Sheet Planner manifest.'

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'manifest_json': ('STRING', {'multiline': True, 'dynamicPrompts': False}),
            'job_index': ('INT', {'default': 0, 'min': 0, 'max': 99}),
        }}

    def select(self, manifest_json, job_index):
        try:
            manifest = json.loads(manifest_json)
            jobs = manifest['jobs']
            if not isinstance(jobs, list) or not 0 <= job_index < len(jobs):
                raise IndexError(job_index)
            job = jobs[job_index]
            x, y, right, bottom = job['rect']
        except (json.JSONDecodeError, KeyError, TypeError, IndexError) as exc:
            raise ValueError('Connect manifest_json from Universal Character Sheet Planner and choose an existing job index.') from exc
        return (job['prompt'], x, y, right - x, bottom - y, job['width'], job['height'],
                json.dumps(job['views'], ensure_ascii=False, separators=(',', ':')))
