from io import StringIO

from django.core.management import call_command
from rest_framework.test import APITestCase

from .models import Usuario


class LoginTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("popular_demo", stdout=StringIO())

    def test_login_devolve_tokens_e_perfil(self):
        resposta = self.client.post(
            "/api/auth/login/", {"username": "dies1", "password": "dies"}, format="json"
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("access", resposta.data)
        self.assertEqual(resposta.data["usuario"]["perfil"], "secretaria")
        self.assertEqual(resposta.data["usuario"]["setor"], "dies")

    def test_senha_errada(self):
        resposta = self.client.post(
            "/api/auth/login/", {"username": "dies1", "password": "errada"}, format="json"
        )
        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(resposta.data["detail"], "Usuário ou senha incorretos.")

    def test_token_funciona_no_eu(self):
        login = self.client.post(
            "/api/auth/login/", {"username": "escola1", "password": "escola"}, format="json"
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        resposta = self.client.get("/api/auth/eu/")
        self.assertEqual(resposta.data["username"], "escola1")
        self.assertEqual(resposta.data["escola_nome"], "Colégio Estadual Atheneu Sergipense")

    def test_sem_token_nao_entra(self):
        self.assertEqual(self.client.get("/api/escolas/").status_code, 401)


class PermissaoTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("popular_demo", stdout=StringIO())

    def entrar_como(self, username):
        self.client.force_authenticate(Usuario.objects.get(username=username))

    def test_todos_leem_escolas(self):
        self.entrar_como("aluno1")
        self.assertEqual(self.client.get("/api/escolas/").status_code, 200)

    def test_rh_nao_cadastra_escola(self):
        self.entrar_como("rh1")
        resposta = self.client.post("/api/escolas/", {"nome": "X"}, format="json")
        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(resposta.data["detail"], "Só o setor DIES pode fazer isso.")

    def test_aluno_nao_ve_professores(self):
        self.entrar_como("aluno1")
        self.assertEqual(self.client.get("/api/professores/").status_code, 403)

    def test_ded_ve_professores_mas_nao_edita(self):
        self.entrar_como("ded1")
        self.assertEqual(self.client.get("/api/professores/").status_code, 200)
        resposta = self.client.post("/api/professores/", {}, format="json")
        self.assertEqual(resposta.status_code, 403)

    def test_usuario_da_escola_precisa_de_escola(self):
        usuario = Usuario(username="x", perfil=Usuario.Perfil.ESCOLA)
        with self.assertRaises(Exception):
            usuario.full_clean()


class SegurancaDasSenhasTest(APITestCase):
    """Pedido do mentor: senha guardada com hashlib e login que não "vaza" pra outro navegador."""

    @classmethod
    def setUpTestData(cls):
        call_command("popular_demo", stdout=StringIO())

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # zera o limite de tentativas de login entre um teste e outro

    def test_banco_guarda_so_o_hash_feito_com_hashlib(self):
        import base64
        import hashlib

        guardado = Usuario.objects.get(username="dies1").password
        self.assertTrue(guardado.startswith("pbkdf2_sha256$1500000$"))
        self.assertNotIn("$dies$", guardado)  # a senha "dies" não aparece em lugar nenhum
        # Refazendo a conta "na mão" com o hashlib chega no mesmo hash
        _, repeticoes, sal, resumo = guardado.split("$")
        na_mao = hashlib.pbkdf2_hmac("sha256", b"dies", sal.encode(), int(repeticoes))
        self.assertEqual(base64.b64encode(na_mao).decode(), resumo)

    def test_mesma_senha_hash_diferente(self):
        from .senhas import conferir

        a = Usuario.objects.create_user("teste_a", password="SenhaIgual#2026")
        b = Usuario.objects.create_user("teste_b", password="SenhaIgual#2026")
        self.assertNotEqual(a.password, b.password)  # o sal muda tudo
        self.assertTrue(conferir("SenhaIgual#2026", a.password))
        self.assertFalse(conferir("senhaigual#2026", a.password))

    def test_senha_antiga_do_django_continua_valendo(self):
        from django.contrib.auth.hashers import PBKDF2PasswordHasher

        usuario = Usuario.objects.create_user("antigo")
        usuario.password = PBKDF2PasswordHasher().encode("Antiga#2026", "salantigo123")
        usuario.save()
        self.assertTrue(usuario.check_password("Antiga#2026"))

    def test_login_nao_devolve_senha_nem_hash(self):
        resposta = self.client.post("/api/auth/login/", {"username": "dies1", "password": "dies"}, format="json")
        self.assertEqual(resposta.status_code, 200)
        texto = str(resposta.data)
        self.assertNotIn("pbkdf2", texto)
        self.assertNotIn("password", resposta.data["usuario"])

    def test_sair_cancela_a_renovacao(self):
        login = self.client.post("/api/auth/login/", {"username": "dies1", "password": "dies"}, format="json")
        refresh = login.data["refresh"]
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/sair/", {"refresh": refresh}, format="json").status_code, 200)
        # Quem copiou o crachá de renovação não consegue mais usar
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code, 401)

    def test_token_invalido_nao_entra(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer inventado.qualquer.coisa")
        self.assertEqual(self.client.get("/api/auth/eu/").status_code, 401)

    def test_limite_de_tentativas_de_login(self):
        for _ in range(10):
            self.client.post("/api/auth/login/", {"username": "dies1", "password": "errada"}, format="json")
        resposta = self.client.post("/api/auth/login/", {"username": "dies1", "password": "dies"}, format="json")
        self.assertEqual(resposta.status_code, 429)

    def test_comando_ver_senha(self):
        saida = StringIO()
        call_command("ver_senha", "dies1", stdout=saida)
        self.assertIn("pbkdf2_sha256", saida.getvalue())
