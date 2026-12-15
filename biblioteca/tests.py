import os
import tempfile
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from contas.models import Usuario

from .models import Leitura, Obra
from .texto import dividir_capitulos, limpar_gutenberg

# Arquivo no formato do Projeto Gutenberg (cabeçalho, linhas quebradas, capítulos, rodapé).
EXEMPLO = """﻿The Project Gutenberg eBook of Livro de Teste

This ebook is for the use of anyone anywhere.

*** START OF THE PROJECT GUTENBERG EBOOK LIVRO DE TESTE ***

Produced by Alguem Digitalizou

LIVRO DE TESTE

CAPITULO PRIMEIRO

DO COMEÇO

Era uma vez uma escola no interior
que tinha uma biblioteca pequena.

Os alunos liam _todos_ os dias.

CAPITULO II

O segundo capítulo fala do caminho
até a escola.

— Vamos ler? perguntou a professora.

CAPITULO III

E assim termina a história.

*** END OF THE PROJECT GUTENBERG EBOOK LIVRO DE TESTE ***

Licença do Projeto Gutenberg que não deve aparecer.
"""


class TextoTest(SimpleTestCase):
    def test_limpa_cabecalho_rodape_e_junta_linhas(self):
        limpo = limpar_gutenberg(EXEMPLO)
        self.assertNotIn("START OF", limpo)
        self.assertNotIn("Licença", limpo)
        self.assertNotIn("Produced by", limpo)
        self.assertIn("Era uma vez uma escola no interior que tinha uma biblioteca pequena.", limpo)
        self.assertIn("Os alunos liam todos os dias.", limpo)  # tira o _itálico_

    def test_tira_caracteres_de_controle(self):
        self.assertEqual(limpar_gutenberg("\u0096 Continue, disse eu."), "Continue, disse eu.")

    def test_divide_capitulos_com_subtitulo(self):
        capitulos = dividir_capitulos(limpar_gutenberg(EXEMPLO))
        self.assertEqual([t for t, _ in capitulos], ["CAPITULO PRIMEIRO · DO COMEÇO", "CAPITULO II", "CAPITULO III"])
        self.assertIn("— Vamos ler? perguntou a professora.", capitulos[1][1])  # fala não vira título

    def test_dona_nao_vira_numero_romano(self):
        texto = "CAPITULO VI\n\nTexto do seis.\n\nCAPITULO VII\n\nD. GLÓRIA\n\nTexto sobre D. Glória.\n\nCAPITULO VIII\n\nFim."
        self.assertEqual([t for t, _ in dividir_capitulos(texto)], ["CAPITULO VI", "CAPITULO VII · D. GLÓRIA", "CAPITULO VIII"])

    def test_livro_so_com_numeros_romanos(self):
        texto = "I\n\nPrimeiro texto.\n\nII\n\nSegundo texto.\n\nIII\n\nTerceiro texto."
        self.assertEqual([t for t, _ in dividir_capitulos(texto)], ["I", "II", "III"])

    def test_sem_capitulos_divide_em_partes(self):
        texto = "\n\n".join(f"Parágrafo {n} " + "palavra " * 300 for n in range(20))
        partes = dividir_capitulos(texto)
        self.assertGreater(len(partes), 1)
        self.assertEqual(partes[0][0], "Parte 1")
        self.assertEqual(sum(p.count("Parágrafo") for _, p in partes), 20)  # nenhum parágrafo se perde


class ImportarTest(SimpleTestCase):
    databases = {"default"}

    def test_importa_arquivo_local_e_aguenta_sem_internet(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(EXEMPLO)
        try:
            # Sem internet: só a obra com arquivo local ganha texto; as outras ficam "em breve".
            with mock.patch("urllib.request.urlopen", side_effect=OSError("sem rede")):
                call_command("importar_obras", "--arquivo", f"55752={f.name}", stdout=StringIO())
        finally:
            os.unlink(f.name)
        dom = Obra.objects.get(gutenberg_id=55752)
        self.assertEqual(dom.titulo, "Dom Casmurro")
        self.assertEqual(dom.capitulos.count(), 3)
        self.assertEqual(Obra.objects.filter(capitulos__isnull=True).count(), 6)


class ObraApiTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("popular_demo", stdout=StringIO())
        cls.obra = Obra.objects.create(titulo="Livro de Teste", autor="Autora", cor="#123456")
        for n, (titulo, texto) in enumerate(dividir_capitulos(limpar_gutenberg(EXEMPLO)), start=1):
            cls.obra.capitulos.create(ordem=n, titulo=titulo, texto=texto)
        Obra.objects.create(titulo="Ainda sem texto", autor="Outro")
        Obra.objects.create(titulo="Escondida", autor="X", ativa=False)

    def entrar(self, username):
        self.client.force_authenticate(Usuario.objects.get(username=username))

    def test_precisa_de_login(self):
        self.assertEqual(self.client.get("/api/obras/").status_code, 401)

    def test_estante(self):
        self.entrar("aluno1")
        lista = self.client.get("/api/obras/").data
        titulos = {o["titulo"]: o for o in lista}
        self.assertNotIn("Escondida", titulos)
        self.assertTrue(titulos["Livro de Teste"]["disponivel"])
        self.assertEqual(titulos["Livro de Teste"]["total_capitulos"], 3)
        self.assertFalse(titulos["Ainda sem texto"]["disponivel"])
        self.assertIsNone(titulos["Livro de Teste"]["minha_leitura"])
        self.assertNotIn("capitulos", titulos["Livro de Teste"])  # a lista não carrega o texto

    def test_ler_capitulo(self):
        self.entrar("aluno1")
        detalhe = self.client.get(f"/api/obras/{self.obra.pk}/").data
        self.assertEqual(len(detalhe["capitulos"]), 3)
        cap = self.client.get(f"/api/obras/{self.obra.pk}/capitulos/2/").data
        self.assertEqual(cap["ordem"], 2)
        self.assertIn("— Vamos ler? perguntou a professora.", cap["paragrafos"])
        self.assertEqual(self.client.get(f"/api/obras/{self.obra.pk}/capitulos/9/").status_code, 404)

    def test_salva_onde_parou(self):
        self.entrar("aluno1")
        base = f"/api/obras/{self.obra.pk}/leitura/"
        self.assertEqual(self.client.get(base).data["capitulo"], 1)  # nunca abriu: começo
        salvo = self.client.put(base, {"capitulo": 2, "posicao": 0.5}, format="json").data
        self.assertEqual(salvo["percentual"], 50)  # (1 capítulo inteiro + meio) de 3
        self.assertFalse(salvo["concluida"])
        self.assertEqual(self.client.get(base).data["capitulo"], 2)
        estante = self.client.get("/api/obras/").data
        self.assertEqual(next(o for o in estante if o["id"] == self.obra.pk)["minha_leitura"]["capitulo"], 2)
        # Chegou ao fim do último capítulo: terminou (e continua terminada se voltar para reler).
        self.assertTrue(self.client.put(base, {"capitulo": 3, "posicao": 1}, format="json").data["concluida"])
        self.assertTrue(self.client.put(base, {"capitulo": 1, "posicao": 0}, format="json").data["concluida"])
        self.assertEqual(Leitura.objects.filter(obra=self.obra).count(), 1)

    def test_cada_um_tem_a_sua_leitura(self):
        self.entrar("aluno1")
        self.client.put(f"/api/obras/{self.obra.pk}/leitura/", {"capitulo": 3, "posicao": 0.2}, format="json")
        self.entrar("professor1")
        self.assertEqual(self.client.get(f"/api/obras/{self.obra.pk}/leitura/").data["capitulo"], 1)

    def test_valida_entrada(self):
        self.entrar("aluno1")
        base = f"/api/obras/{self.obra.pk}/leitura/"
        self.assertEqual(self.client.put(base, {"capitulo": 0, "posicao": 0.5}, format="json").status_code, 400)
        self.assertEqual(self.client.put(base, {"capitulo": 1, "posicao": 2}, format="json").status_code, 400)
        sem_texto = Obra.objects.get(titulo="Ainda sem texto")
        resposta = self.client.put(f"/api/obras/{sem_texto.pk}/leitura/", {"capitulo": 1, "posicao": 0}, format="json")
        self.assertEqual(resposta.status_code, 400)
        # Capítulo além do fim: fica no último.
        self.assertEqual(self.client.put(base, {"capitulo": 99, "posicao": 0}, format="json").data["capitulo"], 3)
