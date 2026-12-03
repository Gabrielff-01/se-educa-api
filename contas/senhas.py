"""Como o SE Educa guarda as senhas (pedido do mentor: usar o hashlib).

A senha NUNCA é guardada como a pessoa digitou. O banco guarda só um "resumo" (hash)
calculado pelo hashlib, a biblioteca de criptografia que já vem com o Python.

Por que hash e não "criptografia que dá pra abrir"?
    Criptografia comum tem uma chave que desfaz o embaralhamento. Se alguém roubar o banco
    E a chave, lê todas as senhas. O hash é de mão única: dá pra calcular o resumo a partir
    da senha, mas não dá pra voltar do resumo pra senha. No login, a gente calcula o resumo
    do que a pessoa digitou e compara com o guardado.

O que vai no banco (campo "password" da tabela de usuários):

    pbkdf2_sha256$1500000$Xk2c9...$q8Hk3...=
    |             |       |        |
    |             |       |        +-- o hash (32 bytes em base64)
    |             |       +----------- o "sal": texto aleatório, diferente pra cada senha
    |             +------------------- quantas vezes o SHA-256 é repetido (1,5 milhão)
    +--------------------------------- o algoritmo: PBKDF2 com HMAC-SHA256

    - Sal: duas pessoas com a senha "escola123" ficam com hashes diferentes, e as tabelas
      prontas de senhas comuns ("rainbow tables") não servem pra nada.
    - 1,5 milhão de repetições: pra quem tenta adivinhar a senha, cada tentativa fica lenta
      (milhões de tentativas viram anos). Pra quem faz login, é só uma fração de segundo.

O SenhaComHashlib abaixo é o que o Django usa pra TODA senha do sistema (veja
PASSWORD_HASHERS no settings.py): o login, o set_password do popular_demo, o
"criar acesso" da escola e do RH e a senha do pedido de matrícula pela internet.
Ele faz exatamente a conta padrão do Django (o mesmo formato "pbkdf2_sha256"), por isso
as senhas que já estavam no banco continuam funcionando, só que agora a conta está
escrita aqui, à vista, com o hashlib.
"""

import base64
import hashlib
import hmac
import secrets

from django.contrib.auth.hashers import PBKDF2PasswordHasher

ALGORITMO = "pbkdf2_sha256"
REPETICOES = 1_500_000  # o mesmo número que o Django 6.1 recomenda


def calcular_hash(senha: str, sal: str, repeticoes: int = REPETICOES) -> str:
    """O coração de tudo: PBKDF2 com HMAC-SHA256, direto do hashlib. Devolve em base64."""
    resumo = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal.encode("utf-8"), repeticoes)
    return base64.b64encode(resumo).decode("ascii")


def novo_sal() -> str:
    """Texto aleatório e imprevisível (o módulo secrets é o certo pra isso, não o random)."""
    return secrets.token_urlsafe(16)


def separar(guardado: str) -> dict:
    """Quebra "pbkdf2_sha256$1500000$sal$hash" nas 4 partes."""
    algoritmo, repeticoes, sal, resumo = guardado.split("$", 3)
    return {"algoritmo": algoritmo, "repeticoes": int(repeticoes), "sal": sal, "hash": resumo}


def conferir(senha: str, guardado: str) -> bool:
    """Confere uma senha com o que está no banco, refazendo a conta com o hashlib.

    hmac.compare_digest compara em tempo constante: não "entrega" pelo tempo de resposta
    quantas letras do hash bateram.
    """
    partes = separar(guardado)
    if partes["algoritmo"] != ALGORITMO:
        return False
    calculado = calcular_hash(senha, partes["sal"], partes["repeticoes"])
    return hmac.compare_digest(calculado, partes["hash"])


class SenhaComHashlib(PBKDF2PasswordHasher):
    """O "hasher" do SE Educa: o Django chama ele pra criar e conferir senhas.

    Herda do hasher padrão (assim o Django sabe tudo o que precisa: nome, como mostrar no
    admin, quando atualizar senhas antigas), mas a conta em si é a nossa, com o hashlib.
    """

    algorithm = ALGORITMO
    iterations = REPETICOES

    def salt(self):
        return novo_sal()

    def encode(self, password, salt, iterations=None):
        self._check_encode_args(password, salt)
        repeticoes = iterations or self.iterations
        return f"{ALGORITMO}${repeticoes}${salt}${calcular_hash(password, salt, repeticoes)}"

    def verify(self, password, encoded):
        return conferir(password, encoded)
