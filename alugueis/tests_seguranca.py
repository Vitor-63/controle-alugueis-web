from django.core.exceptions import ValidationError
from django.test import TestCase

from .validators import validar_cpf


class SegurancaTests(TestCase):
    def test_cpf(self):
        validar_cpf("52998224725")
        for ruim in ("11111111111", "52998224724", "abc"):
            with self.assertRaises(ValidationError):
                validar_cpf(ruim)

    def test_bloqueia_tentativas(self):
        dados = {"username": "x", "password": "errada"}
        for _ in range(5):
            r = self.client.post("/admin/login/", dados)
        self.assertEqual(r.status_code, 429)
