import json
import unittest

from sheet.defaults import DEFAULT
from sheet.prompt import compile_sheet
from sheet.universal import UniversalCharacterSheetJob, UniversalCharacterSheetPlanner, build_manifest, render_panel_mask


def compile_default():
    return compile_sheet(DEFAULT, generation='Auto', prompt_format='Natural language',
                         layout_control='Follow generation', use_layout_image=False,
                         style='none', reference_presence={})


class UniversalPlannerTest(unittest.TestCase):
    def test_manifest_is_json_serializable_and_preserves_job_prompts(self):
        result = compile_default()
        manifest = build_manifest(result)
        encoded = json.dumps(manifest, ensure_ascii=False)
        decoded = json.loads(encoded)
        self.assertEqual(decoded['schema'], 'universal-character-sheet-plan/v1')
        self.assertEqual(decoded['width'], result['width'])
        self.assertEqual(decoded['height'], result['height'])
        self.assertEqual(len(decoded['jobs']), len(result['jobs']))
        self.assertEqual([job['prompt'] for job in decoded['jobs']],
                         [job['prompt'] for job in result['jobs']])
        self.assertIn('panels', decoded)
        self.assertIn('references', decoded)

    def test_panel_mask_matches_sheet_dimensions(self):
        result = compile_default()
        mask = render_panel_mask(result)
        self.assertEqual(mask.size, (result['width'], result['height']))
        self.assertEqual(mask.mode, 'RGB')

    def test_job_selector_extracts_prompt_and_geometry(self):
        result = compile_default()
        manifest = build_manifest(result)
        selected = UniversalCharacterSheetJob().select(json.dumps(manifest), 0)
        prompt, x, y, region_width, region_height, sample_width, sample_height, views_json = selected
        job = result['jobs'][0]
        self.assertEqual(prompt, job['prompt'])
        self.assertEqual([x, y, x + region_width, y + region_height], job['rect'])
        self.assertEqual((sample_width, sample_height), (job['width'], job['height']))
        self.assertEqual(json.loads(views_json), job['views'])

    def test_job_selector_rejects_missing_job(self):
        with self.assertRaises(ValueError):
            UniversalCharacterSheetJob().select('{"jobs":[]}', 0)

    def test_job_selector_rejects_negative_index(self):
        result = compile_default()
        manifest = json.dumps(build_manifest(result))
        with self.assertRaises(ValueError):
            UniversalCharacterSheetJob().select(manifest, -1)

    def test_input_types_are_backend_independent(self):
        inputs = UniversalCharacterSheetPlanner.INPUT_TYPES()
        required = inputs['required']
        self.assertIn('character_image', required)
        self.assertIn('state_json', required)
        self.assertNotIn('model', required)
        self.assertNotIn('clip', required)
        self.assertNotIn('vae', required)
        self.assertNotIn('steps', required)
        self.assertEqual(UniversalCharacterSheetPlanner.RETURN_TYPES[1], 'MASK')

    def test_package_exports_universal_nodes(self):
        import importlib.util
        import sys

        spec = importlib.util.spec_from_file_location('character_sheet_pkg', '__init__.py', submodule_search_locations=['.'])
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
            self.assertEqual(module.NODE_CLASS_MAPPINGS['UniversalCharacterSheetPlanner'].__name__, 'UniversalCharacterSheetPlanner')
            self.assertEqual(module.NODE_CLASS_MAPPINGS['UniversalCharacterSheetJob'].__name__, 'UniversalCharacterSheetJob')
            self.assertEqual(module.NODE_DISPLAY_NAME_MAPPINGS['UniversalCharacterSheetPlanner'], 'Universal Character Sheet Planner')
        finally:
            sys.modules.pop(spec.name, None)


if __name__ == '__main__':
    unittest.main()
