"""El reparto entre modelos cuando Cloudflare va lento, se corta o no contesta (con modelos de mentira)."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dataclasses  # noqa: E402

from server.config import Settings  # noqa: E402
from server.services.llm import _FIN, Cortado, Modelos, SinModelo  # noqa: E402


class Prueba(unittest.TestCase):
    def monta(self, guion):
        s = dataclasses.replace(Settings.from_env(), data_dir=Path(tempfile.mkdtemp()), cf_token="x", cf_account_id="x")
        m = Modelos(s)

        def dictar(modelo, mensajes, maximo, temperatura, buzon, sobra):
            for paso in guion[modelo]:
                if isinstance(paso, float):
                    time.sleep(paso)
                elif paso == "fin":
                    buzon.put((modelo, _FIN))
                elif not sobra.is_set():
                    buzon.put((modelo, paso))
            buzon.put((modelo, None))
        m._dictar = dictar
        return m

    def pide(self, m):
        return "".join(m.redactar(("a", "b"), [], paciencia=0.15))

    def test_normal(self):
        self.assertEqual(self.pide(self.monta({"a": ["ho", "la", "fin"], "b": ["mal", "fin"]})), "hola")

    def test_lento_gana_el_suplente(self):
        self.assertEqual(self.pide(self.monta({"a": [0.6, "tarde", "fin"], "b": ["sup", "lente", "fin"]})), "suplente")

    def test_lento_pero_llega_antes(self):
        self.assertEqual(self.pide(self.monta({"a": [0.25, "yo", "fin"], "b": [0.6, "no", "fin"]})), "yo")

    def test_fallo_del_primero(self):
        self.assertEqual(self.pide(self.monta({"a": [], "b": ["ok", "fin"]})), "ok")

    def test_cortado_a_medias(self):
        with self.assertRaises(Cortado):
            self.pide(self.monta({"a": ["medi"], "b": []}))

    def test_ninguno(self):
        with self.assertRaises(SinModelo):
            self.pide(self.monta({"a": [], "b": []}))

    def test_vacio_pasa_al_siguiente(self):
        self.assertEqual(self.pide(self.monta({"a": ["fin"], "b": ["ok", "fin"]})), "ok")

    def test_un_tropiezo_no_aparta_y_dos_si(self):
        m = self.monta({"a": [], "b": []})
        m._fallo("a", None, TimeoutError())
        self.assertEqual(m._disponibles(("a", "b")), ["a", "b"])
        m._fallo("a", None, TimeoutError())
        self.assertEqual(m._disponibles(("a", "b")), ["b", "a"])


if __name__ == "__main__":
    unittest.main()
