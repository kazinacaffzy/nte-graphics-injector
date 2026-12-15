#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import nte_graphics_injector as app

FLAGS = (
    "UI.ShowLumenSettings=1",
    "UI.ShowRayTracingSettings=1",
    "UI.ShowFullRayTracingSettings=1",
)


class TestLumenRayTracingFlags(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = app.build_lumen_only_payload(
            profile_name="Caffzy Dark Realism"
        )

    def test_all_flags_are_in_valid_system_settings_payload(self):
        self.assertTrue(all(flag in self.payload for flag in FLAGS))
        self.assertEqual(app.validate_lumen_payload(self.payload), [])

    def test_invalid_flag_value_is_rejected(self):
        payload = self.payload.replace(
            FLAGS[0], "UI.ShowLumenSettings=2"
        )
        self.assertTrue(app.validate_lumen_payload(payload))

    def test_flag_in_wrong_section_is_rejected(self):
        payload = self.payload.replace(
            "[SystemSettings]\n" + FLAGS[0],
            "[WrongSection]\n" + FLAGS[0],
        )
        self.assertTrue(app.validate_lumen_payload(payload))

    def test_duplicate_flag_is_rejected(self):
        payload = self.payload.replace(
            FLAGS[0], FLAGS[0] + "\n" + FLAGS[0]
        )
        self.assertTrue(app.validate_lumen_payload(payload))

    def test_lf_configuration_restores_exactly(self):
        original = (
            "[SystemSettings]\n"
            "UI.ShowRayTracingSettings=0\n"
            "r.CustomSetting=7\n"
            "\n"
            "[OtherSection]\n"
            "KeepMe=42\n"
        )
        merged = app.merge_lumen_config(original, self.payload)
        self.assertIn(FLAGS[1], merged)
        restored = app.merge_lumen_config(merged, "")
        self.assertEqual(restored, original)

    def test_crlf_configuration_restores_exactly(self):
        original = (
            "[SystemSettings]\n"
            "UI.ShowRayTracingSettings=0\n"
            "r.CustomSetting=7\n"
            "\n"
            "[OtherSection]\n"
            "KeepMe=42\n"
        ).replace("\n", "\r\n")
        merged = app.merge_lumen_config(original, self.payload)
        restored = app.merge_lumen_config(merged, "")
        self.assertEqual(restored, original)


    def test_experimental_rt_switches_default_off(self):
        self.assertIn(
            "r.LumenScene.DirectLighting.HardwareRayTracing=0", self.payload
        )
        self.assertIn(
            "r.LumenScene.Radiosity.HardwareRayTracing=0", self.payload
        )
        self.assertEqual(app.validate_lumen_payload(self.payload), [])

    def test_experimental_rt_switches_are_independent(self):
        payload = app.build_lumen_only_payload(
            profile_name="Caffzy Dark Realism",
            enable_rt_direct_lighting=True,
            enable_rt_radiosity=False,
        )
        self.assertIn(
            "r.LumenScene.DirectLighting.HardwareRayTracing=1", payload
        )
        self.assertIn(
            "r.LumenScene.Radiosity.HardwareRayTracing=0", payload
        )
        self.assertEqual(app.validate_lumen_payload(payload), [])

    def test_invalid_experimental_rt_value_is_rejected(self):
        payload = self.payload.replace(
            "r.LumenScene.Radiosity.HardwareRayTracing=0",
            "r.LumenScene.Radiosity.HardwareRayTracing=2",
        )
        self.assertTrue(app.validate_lumen_payload(payload))

    def test_experimental_rt_setting_in_wrong_section_is_rejected(self):
        payload = self.payload.replace(
            "r.LumenScene.DirectLighting.HardwareRayTracing=0",
            "[WrongSection]\nr.LumenScene.DirectLighting.HardwareRayTracing=0",
            1,
        )
        self.assertTrue(app.validate_lumen_payload(payload))



    def test_rt_on_then_off_restores_original_configuration_exactly(self):
        original = (
            "[SystemSettings]\n"
            "r.LumenScene.DirectLighting.HardwareRayTracing=7\n"
            "r.LumenScene.Radiosity.HardwareRayTracing=8\n"
            "r.CustomSetting=42\n"
            "\n"
            "[OtherSection]\n"
            "KeepMe=99\n"
        )

        enabled = app.build_lumen_only_payload(
            profile_name="Caffzy Dark Realism",
            enable_rt_direct_lighting=True,
            enable_rt_radiosity=True,
        )
        first_merge = app.merge_lumen_config(original, enabled)
        self.assertIn("r.LumenScene.DirectLighting.HardwareRayTracing=1", first_merge)
        self.assertIn("r.LumenScene.Radiosity.HardwareRayTracing=1", first_merge)

        disabled = app.build_lumen_only_payload(
            profile_name="Caffzy Dark Realism",
            enable_rt_direct_lighting=False,
            enable_rt_radiosity=False,
        )
        second_merge = app.merge_lumen_config(first_merge, disabled)
        self.assertIn("r.LumenScene.DirectLighting.HardwareRayTracing=0", second_merge)
        self.assertIn("r.LumenScene.Radiosity.HardwareRayTracing=0", second_merge)
        self.assertNotIn("r.LumenScene.DirectLighting.HardwareRayTracing=1", second_merge)
        self.assertNotIn("r.LumenScene.Radiosity.HardwareRayTracing=1", second_merge)

        restored = app.merge_lumen_config(second_merge, "")
        self.assertEqual(restored, original)


if __name__ == "__main__":
    unittest.main()
