"""Shared default designer state."""
from .state_13 import DEFAULT_STATE, serialize_reference13_state

DEFAULT = serialize_reference13_state({**DEFAULT_STATE, 'clothing_mode': 'garment', 'resolution_profile': 'current'})
