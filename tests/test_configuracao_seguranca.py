import os
from pathlib import Path
import subprocess
import sys
import unittest

from configuracao_seguranca import normalizar_secret_key


CHAVE_VALIDA = "9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c"
ROOT = Path(__file__).resolve().parents[1]


class TestSecretKey(unittest.TestCase):
    def test_aceita_chave_longa_e_remove_espacos_externos(self):
        self.assertEqual(normalizar_secret_key(f"  {CHAVE_VALIDA}\n"), CHAVE_VALIDA)

    def test_rejeita_ausente_vazia_placeholder_e_curta(self):
        valores = (
            None,
            "",
            "   ",
            "sua_chave_secreta_flask_aqui",
            "FLASK-SECRET-KEY",
            "segredo-curto",
        )
        for valor in valores:
            with self.subTest(valor=valor), self.assertRaises(ValueError):
                normalizar_secret_key(valor)

    def test_rejeita_baixa_variedade_e_padrao_repetido(self):
        for valor in ("a" * 64, "12345678" * 8):
            with self.subTest(valor=valor), self.assertRaises(ValueError):
                normalizar_secret_key(valor)

    def test_erros_nao_revelam_o_valor_recebido(self):
        valor = "segredo-que-nao-deve-aparecer"
        with self.assertRaises(ValueError) as erro:
            normalizar_secret_key(valor)
        self.assertNotIn(valor, str(erro.exception))

    def _importar_app_com_chave(self, chave):
        env = os.environ.copy()
        env.update({
            'FLASK_SECRET_KEY': chave,
            'SUPABASE_URL': env.get('SUPABASE_URL', 'https://exemplo.supabase.co'),
            'SUPABASE_ANON_KEY': env.get('SUPABASE_ANON_KEY', 'anon-ficticio-para-startup'),
            'PYTHONIOENCODING': 'utf-8',
        })
        return subprocess.run(
            [sys.executable, '-c', 'import app'],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_startup_real_rejeita_placeholder_sem_revelar_o_valor(self):
        placeholder = 'sua_chave_secreta_flask_aqui'
        resultado = self._importar_app_com_chave(placeholder)
        saida = resultado.stdout + resultado.stderr
        self.assertNotEqual(resultado.returncode, 0, saida)
        self.assertIn('placeholder público conhecido', saida)
        self.assertNotIn(f'FLASK_SECRET_KEY={placeholder}', saida)

    def test_startup_real_aceita_chave_valida(self):
        resultado = self._importar_app_com_chave(CHAVE_VALIDA)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)


if __name__ == "__main__":
    unittest.main()
