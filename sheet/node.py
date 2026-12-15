"""One visible node. Expand into the installed ComfyUI Core sampling graph."""
import json
import math

from .guide_13 import render_reference13_guide
from .layout import STYLE_PROMPTS, EXTRA_INPUTS
from .prompt import FORMATS, MODES, LAYOUT_CONTROLS, MAX_ASPECT, compile_sheet
from .state_13 import DEFAULT_STATE, serialize_reference13_state

DEFAULT = serialize_reference13_state({**DEFAULT_STATE, 'clothing_mode':'garment', 'resolution_profile':'current'})
MAX_REF_TOKENS = 20480


def reference_size(w, h, cap):
    if min(w,h) <= 0 or max(w,h) > MAX_ASPECT*min(w,h):
        raise ValueError('Use a reference image with an aspect ratio between 1:6 and 6:1.')
    # Keep aspect, avoid upscaling except for the model minimum. Grid units are tokens.
    scale = min(1, 8192/max(w,h), math.sqrt(cap*1024/(w*h)))
    scale = max(scale, 256/min(w,h))
    a,b = max(8,round(w*scale/32)), max(8,round(h*scale/32))
    a,b = min(a,MAX_ASPECT*b), min(b,MAX_ASPECT*a)
    while a*b > cap:
        if a>=b:
            a -= 1
        else:
            b -= 1
    return a*32,b*32


def _guide_crop(guide, job, size):
    from PIL import Image, ImageOps

    crop = guide.crop(job['rect'])
    if crop.size != tuple(job['guide_canvas']):
        # Fit the original crop directly onto the final grid, with centered white margins.
        return ImageOps.pad(crop, size, method=Image.Resampling.LANCZOS, color='white')
    if crop.size != size:
        return crop.resize(size, Image.Resampling.LANCZOS)
    return crop


def _check_tokens(clip, prompt):
    tokens = clip.tokenize(prompt)
    if 'qwen3vl_8b' not in tokens:
        raise ValueError('Load Qwen3-VL 8B with CLIPLoader type ideogram4.')
    count = sum(len(chunk) for chunk in tokens['qwen3vl_8b'])
    if count > 2048:
        raise ValueError(f'Ideogram caption has {count} tokens. Shorten it or choose Grouped or Individual (limit 2048).')


class Ideogram46CharacterSheetDesigner:
    CATEGORY = 'image/Ideogram 4.6'
    FUNCTION = 'generate'
    RETURN_TYPES = ('IMAGE', 'STRING', 'INT', 'INT')
    RETURN_NAMES = ('sheet', 'prompt', 'width', 'height')
    DESCRIPTION = ('Ideogram 4.6 Dev • Qwen3-VL 8B (ideogram4) • FLUX.2 VAE. '
                   'One sheet per run. Use Individual to isolate difficult views. BBOX is experimental.')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'model': ('MODEL', {'rawLink': True}),
            'clip': ('CLIP',),
            'vae': ('VAE', {'rawLink': True}),
            'character_image': ('IMAGE',),
            'state_json': ('STRING', {'default': DEFAULT, 'multiline': True, 'dynamicPrompts': False}),
            'seed': ('INT', {'default': 42, 'min': 0, 'max': 2**64-1, 'control_after_generate': True}),
            'steps': ('INT', {'default': 12, 'min': 1, 'max': 200}),
            'generation': (list(MODES), {'default':'Auto', 'tooltip':'Auto selects by views and dimensions. Single pass for speed. Grouped separates heads, bodies, outfits and details. Individual renders one view at a time.'}),
            'prompt_format': (list(FORMATS), {'tooltip':'Instruction JSON follows the official edit schema. BBOX adds experimental panel coordinates.'}),
            'use_layout_image': ('BOOLEAN', {'default': False}),
            'style': (list(STYLE_PROMPTS),),
            'language': (['Auto','English','日本語'],),
            'reference_mp': ('FLOAT', {'default': 1.0, 'min': 0.0, 'max': 16.0, 'step': 0.25,
                'tooltip':'Maximum megapixels per reference, including layout. 0 keeps original resolution within the model budget.'}),
        }, 'optional': {**{name: ('IMAGE',) for name in EXTRA_INPUTS},
            'layout_control': (list(LAYOUT_CONTROLS), {'tooltip':'Follow generation uses automatic layout with Auto generation. Manual uses the layout image switch. Auto always selects the layout automatically.'})},
            'hidden': {'unique_id':'UNIQUE_ID','dynprompt':'DYNPROMPT'}}

    def generate(self, model, clip, vae, character_image, state_json, seed, steps, generation,
                 prompt_format, use_layout_image, style, language, reference_mp,
                 unique_id=None, dynprompt=None, layout_control=LAYOUT_CONTROLS[0], **extras):
        from comfy_execution.graph_utils import GraphBuilder, is_link
        import numpy as np
        import torch
        presence = {name: extras.get(name) is not None for name in EXTRA_INPUTS}
        result = compile_sheet(state_json, generation=generation, layout_control=layout_control, prompt_format=prompt_format,
                               use_layout_image=use_layout_image, style=style, reference_presence=presence)
        use_layout_image = result['guide_enabled']
        for job in result['jobs']:
            _check_tokens(clip, job['prompt'])
        graph = GraphBuilder()
        def op(node_type, **inputs):
            return graph.node(node_type, **inputs).out(0)

        # Keep native loader links cacheable. For arbitrary upstream lists, use this
        # invocation's actual tensor, never re-run the entire list inside a branch.
        def loader_or_value(name, kind, value):
            if dynprompt is not None:
                link = dynprompt.get_node(unique_id)['inputs'].get(name)
                if is_link(link) and dynprompt.get_node(link[0])['class_type'] == kind:
                    return link
            return value

        clip_input = loader_or_value('clip', 'CLIPLoader', clip)
        cap = min(16384, max(384, int(reference_mp*1024)) if reference_mp else 16384)
        refs = {}
        needed = {r['source'] for job in result['jobs'] for r in job['reference_plan']}
        for name, image in [('character_image',character_image), *[(k,extras[k]) for k in EXTRA_INPUTS if presence[k]]]:
            if name not in needed:
                continue
            if not isinstance(image, torch.Tensor) or image.ndim != 4 or image.shape[0] != 1 or image.shape[3] != 3:
                raise ValueError(f'{name}: connect one RGB image, not an image batch.')
            h,w = image.shape[1:3]
            refs[name] = (loader_or_value(name,'LoadImage',image),w,h)

        # A shared reference is encoded once regardless of the number of samplers.
        def plan_sizes(limit):
            sizes = {name: reference_size(w, h, limit) for name, (_, w, h) in refs.items()}
            guides = [reference_size(*job['guide_canvas'], limit) for job in result['jobs']] if use_layout_image else []
            return sizes, guides

        sizes, guide_sizes = plan_sizes(cap)

        def cost(index, job):
            dims = dict(sizes)
            if use_layout_image:
                dims['layout_image'] = guide_sizes[index]
            return sum(math.prod(dims[ref['source']]) // 1024 for ref in job['reference_plan'])

        total = max(cost(i, job) for i, job in enumerate(result['jobs']))
        if total > MAX_REF_TOKENS:
            cap = MAX_REF_TOKENS//max(len(job['reference_plan']) for job in result['jobs'])
            sizes, guide_sizes = plan_sizes(cap)

        def encode(pixels,w,h,size):
            if (w,h) != size:
                pixels = op('ImageScale', image=pixels, width=size[0], height=size[1], upscale_method='lanczos', crop='disabled')
            return op('VAEEncode', pixels=pixels, vae=vae)

        latents = {name:encode(*ref,sizes[name]) for name,ref in refs.items()}
        guide = render_reference13_guide(result['guide_geometry'],result['layout']) if use_layout_image else None
        width,height = result['width'],result['height']
        sampler = op('KSamplerSelect', sampler_name='euler')
        sheet = None
        for index,job in enumerate(result['jobs']):
            x,y,r,b = job['rect']
            w,h = job['width'],job['height']
            positive = op('CLIPTextEncode', clip=clip_input, text=job['prompt'])
            if guide is not None:
                crop = _guide_crop(guide, job, guide_sizes[index])
                pixels = torch.from_numpy(np.asarray(crop,dtype=np.float32)/255.0).unsqueeze(0)
                latents['layout_image'] = op('VAEEncode', pixels=pixels, vae=vae)
            for ref in job['reference_plan']:
                positive = op('ReferenceLatent', conditioning=positive, latent=latents[ref['source']])
            latent = op('EmptyFlux2LatentImage',width=w,height=h,batch_size=1)
            sigmas = op('Ideogram4Scheduler',steps=steps,width=w,height=h,mu=1.25,std=2.25,alpha=0.25)
            noise = op('RandomNoise',noise_seed=(seed+index) % (2**64))
            guider = op('BasicGuider',model=model,conditioning=positive)
            sampled = op('SamplerCustomAdvanced',noise=noise,guider=guider,sampler=sampler,sigmas=sigmas,latent_image=latent)
            image = op('VAEDecode',samples=sampled,vae=vae)
            if (x,y,r,b) == (0,0,width,height):
                sheet = image
            else:
                if sheet is None:
                    sheet = op('EmptyImage',width=width,height=height,batch_size=1,color=0xffffff)
                # Fit without clipping or stretching the figure in narrow custom panels.
                scale = min((r-x)/w,(b-y)/h)
                rw,rh = max(1,round(w*scale)),max(1,round(h*scale))
                image = op('ImageScale',image=image,width=rw,height=rh,upscale_method='lanczos',crop='disabled')
                sheet = op('ImageCompositeMasked',destination=sheet,source=image,
                           x=x+(r-x-rw)//2,y=y+(b-y-rh)//2,resize_source=False)
        for job in result['jobs']:
            if 'center_panels' in job:
                sheet = op('Ideogram46CenterRow', image=sheet, bounds=json.dumps([job['rect'], job['center_panels']]))
        return {'result':(sheet,result['prompt'],width,height),'expand':graph.finalize()}
