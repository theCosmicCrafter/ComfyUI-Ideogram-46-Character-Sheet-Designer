"""Compile an ordered edit caption and a matching set of render regions."""
import json
from math import ceil
from .appearance_policy_13 import build_appearance_policy, ROLE_NAMES
from .compiler import PART_RULES, StateValidationError
from .layout import EXTRA_INPUTS, STYLE_PROMPTS, plan_layout
from .state_13 import part_views, applicable_settings
from .view_catalog_13 import PORTRAIT_IDS, VIEW_DETAILS, EXPRESSION_DESCRIPTIONS, BODY_IDS, CLOTHING_IDS, NATURAL_VIEW_PROMPTS, OPEN_ANGLE

FORMATS = ('Instruction JSON', 'BBOX JSON', 'Natural language')
MODES = ('Single pass', 'Grouped', 'Individual', 'Auto')
LAYOUT_CONTROLS = ('Follow generation', 'Auto', 'Manual')
MAX_ASPECT = 6
AUTO_POSE = ('Center each figure in its own equal-width column. Keep the same relaxed A-pose in every view, '
             'both arms angled slightly away from the torso, hands clear of the hips, feet apart. '
             'Preserve the original silhouette, clothing and accessories. '
             'If the reference has a tail, keep it visible in side and back views.')
DEFAULTS = {key: detail for key, (_, detail) in VIEW_DETAILS.items()}
DEFAULTS.update(
    clothing_front='Lay out the complete outfit flat, seen from the front, neckline through hem. Garments only, without a wearer.',
    clothing_back='Lay out the same complete outfit flat, viewed directly from behind. Show the rear construction without a wearer.',
)
DEFAULTS.update({k: 'Show ' + v + '.' for k, v in EXPRESSION_DESCRIPTIONS.items()})
SETTINGS = {
    'bare': 'Bare hands.', 'gloved': 'Gloves on both hands.',
    'shod': 'Show the footwear.', 'unshod': 'Remove shoes, keeping any socks or tights.',
    'pants': 'Wear trousers.', 'skirt_robe': 'Keep a skirt or robe silhouette.',
    'short_skirt': 'Retain the original short skirt hem position relative to the thighs.',
}


def _references(state, presence, guided):
    pairs = [('character_image', 'character')]
    if guided:
        pairs.insert(0, ('layout_image', 'layout'))
    pairs.extend((name, state.get('reference_roles', {}).get(name, 'same_character'))
                 for name in EXTRA_INPUTS if presence.get(name))
    return [dict(source=name, role=role, picture_number=i, tag=f'image {i}')
            for i, (name, role) in enumerate(pairs, 1)]


def _regions(result, generation):
    w, h = result['layout']['canvas']
    panels = result['guide_geometry']['panels']
    if generation == 'Single pass' or len(panels) == 1:
        return [([0, 0, w, h], panels)]
    groups = {}
    for p in panels:
        view = p['id']
        key = view
        if generation == 'Grouped':
            key = 'details' if view in ('hands', 'feet') else view.split('_')[0]
        groups.setdefault(key, []).append(p)
    regions = []
    for group in groups.values():
        left, top, right, bottom = zip(*(p['bounds'] for p in group))
        rect = [min(left), min(top), max(right), max(bottom)]
        # Custom layouts can interleave families. Avoid drawing over another view.
        if any(x < rect[2] and y < rect[3] and r > rect[0] and b > rect[1]
               for p in panels if p not in group for x,y,r,b in [p['bounds']]):
            return _regions(result, 'Individual')
        # A portrait column spans the sheet height, but its artwork occupies
        # only the middle band. Use the same band for sampling and compositing.
        if (all(p['id'] in PORTRAIT_IDS for p in group)
                and any(p['id'] in BODY_IDS for p in panels)):
            y0 = min(p['rect'][1] for p in group)
            y1 = max(p['rect'][1] + p['rect'][3] for p in group)
            if rect[1] <= y0 < y1 <= rect[3] and rect[2] - rect[0] <= MAX_ASPECT * (y1 - y0):
                rect[1], rect[3] = y0, y1
                group = [dict(p, bounds=[l, max(t, y0), r, min(b, y1)])
                         for p in group for l,t,r,b in [p['bounds']]]
        regions.append((rect, group))
    return regions if len(regions) > 1 else [([0, 0, w, h], panels)]


def region_size(rect):
    x, y, r, b = rect
    w, h = r-x, b-y
    if min(w,h) < 1:
        raise StateValidationError('Increase the sheet size to fit all views.', 'empty_region')
    scale = max(1, 256/min(w,h))
    a, b = [ceil(side*scale/32)*32 for side in (w,h)]
    a, b = max(a, ceil(b/(32*MAX_ASPECT))*32), max(b, ceil(a/(32*MAX_ASPECT))*32)
    if a*b > 4096**2 or max(a,b) > 8192:
        raise StateValidationError('A split region exceeds the model size limit. Choose Single pass or change the sheet dimensions.', 'region_too_large')
    return a,b


def _sized_regions(result, generation):
    return [(rect, panels, region_size(rect)) for rect, panels in _regions(result, generation)]


def guide_canvas(rect):
    """Minimum canvas for the internal crop, before reference scaling and grid alignment."""
    x, y, right, bottom = rect
    w, h = right - x, bottom - y
    return [max(w, ceil(h / MAX_ASPECT)), max(h, ceil(w / MAX_ASPECT))]


def _position(panel, rect, panels):
    x,y,r,b = rect
    l,t,u,v = panel['bounds']
    box = [round(1000*n/d) for n,d in [(t-y,b-y),(l-x,r-x),(v-y,b-y),(u-x,r-x)]]
    if len(panels) == 1:
        return 'Centered', box
    columns = sorted({(p['bounds'][0]+p['bounds'][2])//2 for p in panels})
    col = columns.index((l+u)//2)
    horizontal = ('left', 'right')[col] if len(columns)==2 else (
        ('left','center','right')[col] if len(columns)==3 else f'column {col+1} from the left')
    vertical = '' if v-t > .75*(b-y) else ('top ' if box[0]+box[2] < 800 else
                                           'bottom ' if box[0]+box[2] > 1200 else 'middle ')
    return (vertical + (horizontal if len(columns)>1 else 'center')).capitalize(), box


def _job_references(state, panels, refs):
    # Do not feed e.g. a face close-up to a back-only render. Pack the remaining
    # slots in wire order and use this exact plan for both the caption and latents.
    scope = {**state, 'views': [p['id'] for p in panels]}
    if state.get('expression_sheet'):
        scope.update(views=['face_front'], clothing_type='reference')
    used = {r['source'] for r in build_appearance_policy(scope, refs)}
    selected = [r for r in refs if r['role'] in ('layout','character','same_character') or r['source'] in used]
    return [dict(r, picture_number=i, tag=f'image {i}') for i,r in enumerate(selected,1)]


def _trait_parts(state, view, *, projected=False):
    if state.get('expression_sheet'):
        view = 'face_front'
    body = view in BODY_IDS
    rear = view in ('face_back', 'body_back')
    head = view.startswith('face_') or body
    scopes = {'visible': head or view in ('hands','feet'), 'head': head,
              'face': head and not rear, 'body': body, 'back': rear,
              'hands': body or view == 'hands', 'feet': body or view == 'feet',
              'clothing': body or view in CLOTHING_IDS}
    # The frontal screen order holds through both 45 degree views.
    if projected and view in ('face_front','face_3q_left','face_3q_right'):
        sides = [('right','screen left'), ('left','screen right')]
    elif view in ('face_left','body_left','face_right','body_right'):
        # Legacy IDs name the turn. A profile facing screen-right shows
        # the subject's right side. Its pose already specifies direction.
        visible = 'left' if view.endswith('_right') else 'right'
        sides = [(visible, '' if projected else 'visible ' + visible)]
    elif view in ('face_3q_left','face_3q_right'):
        near, far = ('right','left') if view.endswith('_left') else ('left','right')
        sides = [(near,'near '+near), (far,'partly occluded '+far)]
    elif rear or view == 'clothing_back':
        sides = [('left','left (screen left)'),('right','right (screen right)')]
    elif view in ('face_front','body_front','clothing_front'):
        sides = [('left','left (screen right)'),('right','right (screen left)')]
    else:
        sides = [('left','left'),('right','right')]
    parts = []
    for row in state.get('traits', ()):
        if not row['enabled'] or not scopes[row['scope']]:
            continue
        values = [row['common'].strip()] if row['common'].strip() else []
        values.extend((label+' '+row[key].strip()).strip() for key,label in sides if row[key].strip())
        if values:
            name = row['name'].strip()
            parts.append((name+': ' if name else '') + ', '.join(values))
    return list(dict.fromkeys(parts))


def _features(parts):
    return ' ' + '; '.join(parts) + '.' if parts else ''


def _caption(job, state, refs, defaults, style, fmt, sided, automatic):
    rect, panels = job
    guided = refs[0]['role'] == 'layout'
    source = 'image 2' if guided else 'image 1'
    views = [p['id'] for p in panels]
    expressions = state.get('expression_sheet')
    portraits = [v for v in views if v.startswith('face_')]
    custom_pose = any(v in state.get('view_prompts', {}) for v in portraits)
    # Give small asymmetric details room without competing full-body framing.
    close_up = (sided and not guided and not expressions and not custom_pose
                and len(views) == len(portraits) > 1)
    garment = all(v in CLOTHING_IDS for v in views)
    subject = 'outfit' if garment else 'character'
    header = (f'Replace the layout placeholders in image 1 with the {subject} from {source}. '
              'Use image 1 only for placement and viewing directions. ' if guided else
              f'Recompose the {subject} from {source} on a new canvas. ')
    if len(views) > 1:
        angles = 'distinct viewing angles' if close_up else 'separate views'
        header += f'Show exactly {len(views)} {angles} on clean white, without borders, captions or extra figures.'
        if (automatic and not guided and all(v in BODY_IDS for v in views)
                and not any(v in state.get('view_prompts', {}) for v in views)):
            header += (' Show the character at full standing height, keeping the original build.'
                       ' Allow the legs their full natural length. Align the ground line in all views.')
        elif not close_up:
            header += ' Match scale and baseline across full figures.'
    else:
        header += 'Show one view on seamless white with a small white margin.'
    if expressions:
        header += ' Front portraits, identical head scale and shoulders, varying only the expression.'
    # Number grid cells so panel position and anatomical direction never
    # compete for the words left/right in an unguided turnaround.
    grid = not guided and len(portraits) == len(views) == 6 and not expressions
    if grid:
        rows = sorted({p['bounds'][1] for p in panels})
        columns = sorted({p['bounds'][0] for p in panels})
        header += (f' Arrange the same subject in {len(rows)} rows of {len(columns)} equal portraits, '
                   'read in row-major order.')
    if portraits and not expressions:
        header += (' Use equally scaled head-and-shoulders close-ups with the full head in frame.'
                   if close_up else ' Portraits include the entire head through the upper chest.')
        if not custom_pose:
            header += (' Eye-level turnaround: rotate head and shoulders together around a vertical axis.'
                       ' Keep the same expression and gaze aligned with the facing direction.')
    # Keep anatomical labels in the panel inspector and in custom poses.
    panel_features = {v: _trait_parts(state, v) for v in views}
    features = panel_features.copy()
    if not guided and not expressions and len(portraits) == len(views):
        for v in portraits:
            if panel_features[v] and v != 'face_back' and v not in state.get('view_prompts', {}):
                features[v] = _trait_parts(state, v, projected=True)
    shared = []
    if len(views) > 1:
        common = set.intersection(*(set(parts) for parts in features.values()))
        shared = [part for part in features[views[0]] if part in common]
    if any(features.values()):
        header += ' Apply subject-relative features only where visible.' + _features(shared)
    changes, keep, records = [], [], []
    ordered = sorted(panels, key=lambda p: (p['bounds'][1], p['bounds'][0]))
    for p in ordered:
        view = p['id']
        position, box = _position(p, rect, panels)
        if grid:
            left, top = p['bounds'][:2]
            position = f'Row {rows.index(top) + 1}, column {columns.index(left) + 1}'
        detail = state.get('view_prompts', {}).get(view, defaults[view])
        base = f'{position}, from {source}: {detail}'
        local = _features([part for part in features[view] if part not in shared])
        if local and view in ('face_left','face_right') and features[view] != panel_features[view]:
            local = ' Visible features:' + local
        desc = base + local
        entry = {'type': 'object_reference:object_same' if view in CLOTHING_IDS else 'character_reference:character_modify'}
        if fmt == 'BBOX JSON':
            entry['bbox'] = box
        entry['desc'] = desc
        changes.append(entry)
        records.append((view, base + _features(panel_features[view])))
    scope = {**state, 'views': ['face_front'] if expressions else views}
    if expressions:
        scope.update(clothing_type='reference', part_prompts={})
    overrides = []
    for field in applicable_settings(scope):
        if scope[field] in SETTINGS:
            overrides.append(SETTINGS[scope[field]])
    if scope['clothing_type'] == 'none' and set(views).intersection(BODY_IDS):
        overrides.append('Retain the natural surface, markings and anatomy of the reference creature.')
    for part, text in scope['part_prompts'].items():
        targets = part_views(scope, part)
        if part == 'face':
            targets = [v for v in targets if v not in ('face_back','body_back')]
        if targets:
            overrides.append(f"{PART_RULES[part]['label']} where visible: {text}")
    if overrides:
        changes.append(dict(type='character_reference:character_modify',
                            desc=f'Apply to {source} where visible, overriding matching reference details: ' + ' '.join(overrides)))
    identity = 'facial identity, hairstyle, proportions, colors, markings and outfit design'
    if garment:
        identity = 'outfit construction, fabrics, colors and markings'
    elif portraits and not expressions:
        identity = 'facial structure, eye shape, hair, colors, markings, clothing and accessories in their original positions'
    keep.append(dict(type='object_reference:object_same' if garment else 'character_reference:character_same',
                     desc=f'Preserve {identity} from {source} where visible unless explicitly changed. Keep asymmetry on the correct anatomical side.'))
    roles = {item['source']: item for item in build_appearance_policy(scope, refs)}
    for ref in refs:
        if ref['role'] == 'same_character':
            keep.append(dict(type='character_reference:character_same',
                             desc=f"{ref['tag']} shows the same subject. Use it for compatible unseen details only."))
        elif ref['source'] in roles:
            role = ref['role']
            keep.append(dict(type='character_reference:character_same' if role in ('head','face') else 'object_reference:object_same',
                             desc=f"Use only the {ROLE_NAMES[role]} from {ref['tag']} where visible. Keep the identity and pose instructions above."))
    change_style = [dict(type='style_transfer', desc=f'Change the rendering from {source}. '+STYLE_PROMPTS[style])] if style!='none' else []
    same_style = [] if change_style else [dict(type='style_reference', desc=f'Keep the rendering style of {source}.')]
    instruction = dict(high_level_instruction=header, content_change_instructions=changes,
                       content_that_stay_the_same=keep, style_change_instructions=change_style,
                       style_that_stay_the_same=same_style)
    if fmt == 'Natural language':
        return '\n'.join([header]+[e['desc'] for e in changes+keep+change_style+same_style]), records
    return json.dumps({'instruction_caption':instruction}, separators=(',',':'), ensure_ascii=False), records


def compile_sheet(state_json, *, prompt_format=FORMATS[0], generation=MODES[0], layout_control=LAYOUT_CONTROLS[0], reference_presence=None, **kwargs):
    if prompt_format not in FORMATS or generation not in MODES:
        raise StateValidationError('Unknown caption or generation mode.', 'invalid_request')
    result = plan_layout(state_json, reference_presence=reference_presence, **kwargs)
    if layout_control not in LAYOUT_CONTROLS:
        raise StateValidationError('Invalid layout control.', 'invalid_request')
    state = result['state']
    views = {panel['id'] for panel in result['layout']['panels']}
    heads = {v for v in views if v.startswith('face_')}
    has_body = not views.isdisjoint(BODY_IDS)
    mixed = len({v.split('_')[0] if v not in ('hands','feet') else 'details' for v in views}) > 1
    if layout_control == 'Auto' or (layout_control == 'Follow generation' and generation == 'Auto'):
        # Mannequin guides can leak into full figures and their clothing.
        guide = (mixed and not has_body and not state.get('expression_sheet') and len(heads) >= 2 and
                 bool(heads & {'face_3q_left','face_3q_right','face_back'}) and generation != 'Individual')
        if guide != result['guide_enabled']:
            kwargs['use_layout_image'] = guide
            result = plan_layout(state_json, reference_presence=reference_presence, **kwargs)
            state = result['state']
    automatic = generation == 'Auto'
    if automatic:
        edge = max(result['width'], result['height'])
        # Give portraits and standing figures independent scales.
        split = mixed and ((heads and has_body) or edge <= 2048 or edge >= 4096 or len(views) > 5)
        generation = 'Grouped' if split else 'Single pass'
    # Narrow groups can exceed the model limit after scaling to the minimum side.
    # Resolve the whole plan before assigning references or writing any captions.
    try:
        regions = _sized_regions(result, generation)
    except StateValidationError as exc:
        if not automatic or generation != 'Grouped' or exc.code != 'region_too_large':
            raise
        generation = 'Single pass'
        regions = _sized_regions(result, generation)
    result['resolved_generation'] = generation
    refs = _references(state, reference_presence or {}, result['guide_enabled'])
    defaults = dict(DEFAULTS)
    # Requiring both eyes can conflict with asymmetric coverage or markings.
    sided = any(row['enabled'] and row['scope'] in ('visible', 'head', 'face')
                and (row['left'].strip() or row['right'].strip())
                for row in state.get('traits', ()))
    if heads == views and not result['guide_enabled'] and not state.get('expression_sheet') and not sided:
        defaults['face_3q_left'] = OPEN_ANGLE.format(edge='RIGHT')
        defaults['face_3q_right'] = OPEN_ANGLE.format(edge='LEFT')
    if state['clothing_type'] == 'none' and not state.get('expression_sheet'):
        defaults.update({k:v for k,v in NATURAL_VIEW_PROMPTS.items() if k in BODY_IDS or k in ('hands','feet')})
        defaults['body_left'] += ' Direct the nose and torso toward the RIGHT edge.'
        defaults['body_right'] += ' Direct the nose and torso toward the LEFT edge.'
        defaults['body_back'] += ' Face hidden, back of head visible.'
    if state['hand_state'] == 'bare':
        defaults['hands'] = 'Close-up of two complete bare hands on white.'
    if state['footwear_state'] == 'unshod':
        defaults['feet'] = 'Close-up of both feet without shoes, retaining any socks or tights.'
    jobs, lines = [], {}
    for rect, panels, (w, h) in regions:
        selected = _job_references(state, panels, refs)
        caption_state = state
        center = (automatic and not result['guide_enabled'] and len(panels) > 1
                  and all(p['id'] in BODY_IDS and p['id'] not in state.get('view_prompts', {}) for p in panels)
                  and len({tuple(p['bounds'][1::2]) for p in panels}) == 1)
        if center:
            traits = state.get('traits', [])
            # Respect saved body instructions. Never write the default into the editor.
            if not any(t['enabled'] and t['scope'] in ('body', 'visible') and t['common'].strip() for t in traits):
                pose = dict(scope='body', name='Pose', common=AUTO_POSE, left='', right='', enabled=True)
                caption_state = dict(state, traits=[*traits, pose])
        caption, records = _caption((rect, panels), caption_state, selected, defaults, kwargs.get('style','none'), prompt_format, sided, automatic)
        lines.update(records)
        job = dict(rect=rect, width=w, height=h, views=[p['id'] for p in panels],
                   reference_plan=selected, prompt=caption)
        if result['guide_enabled']:
            job['guide_canvas'] = guide_canvas(rect)
        elif center:
            job['center_panels'] = sorted([[p['bounds'][0] - rect[0], p['bounds'][2] - rect[0]] for p in panels])
        jobs.append(job)
    for panel in result['layout']['panels']:
        panel['content'] = lines[panel['id']]
    result.update(reference_plan=jobs[0]['reference_plan'] if len(jobs)==1 else refs, default_view_prompts=defaults, jobs=jobs,
                  view_prompts=[p['content'] for p in result['layout']['panels']],
                  prompt='\n\n'.join(j['prompt'] for j in jobs))
    return result
