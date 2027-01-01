"""O envio MQTT do Python tem prazo: broker que aceita a conexão e não responde não prende o laço."""
import socket
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import notify  # noqa: E402


class MqttPrazoTest(unittest.TestCase):
    def test_broker_que_nao_responde_sai_em_ate_15_segundos(self):
        # Socket que escuta e nunca responde ao CONNECT.
        mudo = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        mudo.bind(("127.0.0.1", 0))
        mudo.listen(1)
        porta = mudo.getsockname()[1]
        try:
            inicio = time.monotonic()
            with self.assertRaises(RuntimeError) as contexto:
                notify._send_mqtt({"host": "127.0.0.1", "port": porta, "topic": "t",
                                   "username": "", "password": ""}, "oi")
            self.assertLess(time.monotonic() - inicio, 15)
            self.assertIn("não respondeu", str(contexto.exception))
        finally:
            mudo.close()


if __name__ == "__main__":
    unittest.main()
