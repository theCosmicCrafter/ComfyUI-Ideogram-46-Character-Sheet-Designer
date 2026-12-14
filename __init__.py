from .sheet.node import Ideogram46CharacterSheetDesigner
from .sheet.preview import register_routes

NODE_CLASS_MAPPINGS = {"Ideogram46CharacterSheetDesigner": Ideogram46CharacterSheetDesigner}
NODE_DISPLAY_NAME_MAPPINGS = {"Ideogram46CharacterSheetDesigner": "Ideogram 4.6 Character Sheet Designer"}
WEB_DIRECTORY = "./web"
register_routes()
