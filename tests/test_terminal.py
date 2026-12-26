"""Mensagens do terminal: python3 -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import terminal  # noqa: E402


class Messages(unittest.TestCase):
    def test_entrada_e_tamanho(self):
        self.assertEqual(terminal.parse_message('{"type":"input","data":"ls\\r"}'), ("input", "ls\r"))
        self.assertEqual(terminal.parse_message('{"type":"resize","cols":80,"rows":24}'), ("resize", (80, 24)))

    def test_recusa_o_resto(self):
        for raw in ("ls", "[]", "{}", '{"type":"input","data":1}', json.dumps({"type": "resize", "cols": 9999, "rows": 24})):
            with self.assertRaises(ValueError):
                terminal.parse_message(raw)

    def test_pid_dentro_do_container(self):
        self.assertEqual(terminal.container_pid("Name:\tsh\nNSpid:\t4242\t17\nThreads:\t1\n"), 17)


if __name__ == "__main__":
    unittest.main()
