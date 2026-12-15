"""H3 view order and camera conventions; no image or model dependencies."""
from .compiler import PRESETS as LEGACY_PRESETS, VIEW_IDS as LEGACY_VIEW_IDS

BODY_IDS = ('body_front', 'body_left', 'body_right', 'body_back')
PORTRAIT_IDS = ('face_front', 'face_left', 'face_right', 'face_3q_left', 'face_3q_right', 'face_back')
CLOTHING_IDS = ('clothing_front', 'clothing_back')
VIEW_IDS = (*PORTRAIT_IDS, *BODY_IDS, *CLOTHING_IDS, 'hands', 'feet')
# Keep the stored slot IDs so existing custom prompts still open.
EXPRESSION_CONTENT_ALIASES = {'expression_sadness': 'sobbing', 'expression_confusion': 'fear and trembling'}
EXPRESSION_DESCRIPTIONS = {
    'expression_neutral': 'a calm, neutral expression',
    'expression_joy': 'a joyful smile expression',
    'expression_surprise': 'a surprised expression',
    'expression_anger': 'a fierce, angry glare expression',
    'expression_sadness': 'a sad, sobbing expression',
    'expression_confusion': 'a frightened, trembling expression',
}
NATURAL_SURFACE = ('Preserve the character’s natural body surface, colors, markings and body structure from <Picture 1>. '
                   'Keep the visible torso and lower body free of garments. Retain compatible accessories.')
NATURAL_VIEW_PROMPTS = {
    'face_front': 'Front portrait with the complete head and upper chest.',
    'face_left': 'Profile portrait facing image-right, with the complete head and upper chest.',
    'face_right': 'Profile portrait facing image-left, with the complete head and upper chest.',
    'face_3q_left': 'Three-quarter portrait facing image-right, with the complete head and upper chest.',
    'face_3q_right': 'Three-quarter portrait facing image-left, with the complete head and upper chest.',
    'face_back': 'Portrait directly from behind, with the complete head and upper back.',
    'body_front': 'One complete front view in the character’s natural stance, including the entire silhouette.',
    'body_left': 'One complete profile facing image-right in the character’s natural stance, including the entire silhouette.',
    'body_right': 'One complete profile facing image-left in the character’s natural stance, including the entire silhouette.',
    'body_back': 'One complete view directly from behind in the character’s natural stance, including the entire silhouette.',
    'hands': 'One close-up of the character’s hands or forepaws as shown in the reference. Keep their shape and surface markings.',
    'feet': 'One close-up of the character’s feet or hind paws as shown in the reference. Keep their shape and surface markings.',
}
PRESETS = {**LEGACY_PRESETS, 'four_sides': BODY_IDS, 'head': PORTRAIT_IDS, 'clothing': CLOTHING_IDS, 'detail': VIEW_IDS}
PROFILE = 'Strict side profile facing the {edge} edge.'
TURN_45 = 'Three-quarter view, rotated horizontally 45 degrees from front toward the {edge} edge.'
THREE_QUARTER = TURN_45 + ' The far side is foreshortened.'
OPEN_ANGLE = TURN_45 + ' Both eyes in view, the farther eye foreshortened.'

VIEW_DETAILS = {
    'face_front': ('front portrait', 'Front bust facing the viewer.'),
    'face_left': ('screen-right-facing profile portrait', PROFILE.format(edge='RIGHT')),
    'face_right': ('screen-left-facing profile portrait', PROFILE.format(edge='LEFT')),
    'face_3q_left': ('screen-right-facing three-quarter portrait', THREE_QUARTER.format(edge='RIGHT')),
    'face_3q_right': ('screen-left-facing three-quarter portrait', THREE_QUARTER.format(edge='LEFT')),
    'face_back': ('rear portrait', 'Direct rear bust. No face visible.'),
    'body_front': ('full-body front', 'One full-body front view in a neutral standing pose. Include the complete head through both feet or footwear, with empty space above the head and beneath the soles.'),
    'body_left': ('screen-right-facing full-body profile', 'One strict full-body profile in a neutral standing pose. Nose, chest and toes point to the RIGHT edge of the sheet. Include the complete head through feet or footwear; preserve asymmetric clothing.'),
    'body_right': ('screen-left-facing full-body profile', 'One strict full-body profile in a neutral standing pose. Nose, chest and toes point to the LEFT edge of the sheet. Include the complete head through feet or footwear; preserve asymmetric clothing.'),
    'body_back': ('full-body back', 'One direct rear full-body neutral standing view. Include the complete head through feet or footwear. No face visible; do not turn the head.'),
    'clothing_front': ('clothing front', 'One front-facing clothing detail of the same character wearing the outfit. Crop from the base of the neck to the complete lowest garment edge. Keep the head outside the frame and retain naturally visible arms and hands.'),
    'clothing_back': ('clothing back', 'One direct rear clothing detail of the same character wearing the outfit. Crop from the base of the neck to the complete lowest garment edge. Keep the head outside the frame and retain naturally visible arms and hands.'),
    'hands': ('hands detail', 'One isolated close-up of exactly two complete hands, one left and one right, cropped at the wrists. No head, torso or whole figure.'),
    'feet': ('feet and footwear detail', 'One isolated close-up of exactly one left and one right complete foot or footwear, including visible boot shafts. Show enclosing shoe surfaces as continuous material, with skin only through existing openings. No head, torso or whole figure.'),
}
