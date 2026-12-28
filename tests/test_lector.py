"""python3 -m unittest discover tests — el lector tiene que dar lo mismo llegue el texto como llegue."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server.services.writer import Lector  # noqa: E402

ITEMS = [SimpleNamespace(id=i, titulo=t, original=t) for i, t in (("a", "Akira"), ("d", "Devilman Crybaby"), ("c", "Ciudad de las estrellas"), ("x", "Avatar: Fuego y ceniza"))]


def leer(texto, paso, maximo=4, seguido=False):
    lector, sale = Lector(ITEMS, maximo, seguido), []
    for i in range(0, len(texto), paso):
        sale += lector(texto[i:i + paso])
    r = {"texto": "", "orden": [], "motivos": {}}
    for e in sale + lector.fin():
        if e["tipo"] == "ficha":
            r["orden"].append(e["item"].id)
        elif e["tipo"] == "motivo":
            r["motivos"][e["id"]] = r["motivos"].get(e["id"], "") + e["texto"]
        else:
            r["texto"] += e["texto"]
    return r


class Prueba(unittest.TestCase):
    def igual(self, texto, espera, **k):
        for paso in (1, 2, 3, 5, 8, 21, 999):
            self.assertEqual(leer(texto, paso, **k), espera, f"paso {paso}")

    def test_normal(self):
        self.igual("Con **gancho**.\n[1] Akira | Porque sí.\n[4] Avatar: Fuego y ceniza | Por el mar.\n", {"texto": "Con gancho.\n", "orden": ["a", "x"], "motivos": {"a": "Porque sí.", "x": "Por el mar."}})

    def test_numero_equivocado(self):
        self.igual("Hola.\n[3] Devilman Crybaby | Demonios.\n", {"texto": "Hola.\n", "orden": ["d"], "motivos": {"d": "Demonios."}})

    def test_titulo_inventado_y_repetidos(self):
        self.igual("Hola.\n[9] El Padrino | No está.\n[1] Akira | Uno.\n[1] Akira | Dos.", {"texto": "Hola.\n", "orden": ["a"], "motivos": {"a": "Uno."}})

    def test_sin_barra(self):
        largo = "[2] " + "palabra " * 20 + "fin."
        self.igual(largo, {"texto": "", "orden": ["d"], "motivos": {"d": ("palabra " * 20 + "fin.")}})

    def test_varias_fichas_seguidas(self):
        self.igual("[4] [1]\nLa última es esa.", {"texto": "La última es esa.\n", "orden": ["x", "a"], "motivos": {}}, seguido=True)

    def test_maximo(self):
        self.igual("[1] Akira | Uno.\n[2] Devilman Crybaby | Dos.", {"texto": "", "orden": ["a"], "motivos": {"a": "Uno."}}, maximo=1)


if __name__ == "__main__":
    unittest.main()
