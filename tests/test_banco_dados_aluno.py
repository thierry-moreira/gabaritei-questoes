import os
import subprocess
import sys
import unittest
from pathlib import Path


class TestBancoDadosAluno(unittest.TestCase):
    def test_inicializa_sem_app_token_e_nao_envia_x_app_token(self):
        codigo = r'''
import os
from unittest.mock import patch

os.environ.pop('APP_TOKEN', None)
os.environ['SUPABASE_URL'] = 'https://teste.supabase.co'
os.environ['SUPABASE_ANON_KEY'] = 'anon-teste'

with patch('supabase.create_client') as criar_cliente:
    import banco_dados_aluno

    criar_cliente.assert_called_once()
    opcoes = criar_cliente.call_args.kwargs['options']
    assert opcoes.headers == {'Connection': 'close'}, opcoes.headers
    assert not hasattr(banco_dados_aluno, 'app_token')
'''
        raiz = Path(__file__).resolve().parent.parent
        resultado = subprocess.run(
            [sys.executable, '-c', codigo],
            cwd=raiz,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            resultado.returncode,
            0,
            msg=f'stdout:\n{resultado.stdout}\nstderr:\n{resultado.stderr}',
        )


if __name__ == '__main__':
    unittest.main()
