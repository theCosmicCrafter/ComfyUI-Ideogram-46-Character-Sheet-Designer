from .sheet.center import Ideogram46CenterRow
from .sheet.node import Ideogram46CharacterSheetDesigner
from .sheet.preview import register_routes

NODE_CLASS_MAPPINGS = {"Ideogram46CharacterSheetDesigner": Ideogram46CharacterSheetDesigner,
                       "Ideogram46CenterRow": Ideogram46CenterRow}
NODE_DISPLAY_NAME_MAPPINGS = {"Ideogram46CharacterSheetDesigner": "Ideogram 4.6 Character Sheet Designer"}
WEB_DIRECTORY = "./web"
register_routes()
