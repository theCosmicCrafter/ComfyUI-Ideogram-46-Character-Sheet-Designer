from .sheet.center import Ideogram46CenterRow
from .sheet.node import Ideogram46CharacterSheetDesigner
from .sheet.preview import register_routes
from .sheet.universal import UniversalCharacterSheetJob, UniversalCharacterSheetPlanner

NODE_CLASS_MAPPINGS = {"Ideogram46CharacterSheetDesigner": Ideogram46CharacterSheetDesigner,
                       "Ideogram46CenterRow": Ideogram46CenterRow,
                       "UniversalCharacterSheetPlanner": UniversalCharacterSheetPlanner,
                       "UniversalCharacterSheetJob": UniversalCharacterSheetJob}
NODE_DISPLAY_NAME_MAPPINGS = {"Ideogram46CharacterSheetDesigner": "Ideogram 4.6 Character Sheet Designer",
                              "UniversalCharacterSheetPlanner": "Universal Character Sheet Planner",
                              "UniversalCharacterSheetJob": "Universal Character Sheet Job"}
WEB_DIRECTORY = "./web"
register_routes()
