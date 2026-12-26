"""python -m unittest discover -s tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import compose_images
import image_ref

COMPOSE = """# do dono
services:
  web:
    image: 'x/web:1.0'  # fica
  db:
    image: postgres:16
"""


class ComposeTest(unittest.TestCase):
    def test_changes_only_the_image(self):
        text = compose_images.replace(COMPOSE, {"web": "x/web:1.1@sha256:a"})
        self.assertEqual(text, COMPOSE.replace("'x/web:1.0'", "x/web:1.1@sha256:a"))

    def test_shared_anchor_is_refused(self):
        with self.assertRaises(ValueError):
            compose_images.replace("services:\n  a:\n    image: &i x:1\n  b:\n    image: *i\n", {"a": "x:2"})


class RefTest(unittest.TestCase):
    def test_same_tag_ignores_digest_and_short_name(self):
        self.assertTrue(image_ref.same_tag("nginx", "docker.io/library/nginx:latest@sha256:a"))
        self.assertFalse(image_ref.same_tag("nginx:1", "nginx:2"))


if __name__ == "__main__":
    unittest.main()
