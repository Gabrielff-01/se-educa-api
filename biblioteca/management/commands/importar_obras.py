"""Cadastra as obras de acesso livre e baixa os textos (domínio público) do Projeto Gutenberg.

    python manage.py importar_obras                 # cadastra o catálogo e baixa o que falta
    python manage.py importar_obras --forcar        # baixa de novo, mesmo as que já têm texto
    python manage.py importar_obras --arquivo 55752=dom_casmurro.txt   # usa um .txt do seu PC

Roda no deploy (build.sh). Se o download falhar, a obra continua no catálogo como "em breve"
e o deploy segue normalmente: na próxima vez, o comando tenta de novo.
"""

import urllib.request

from django.core.management.base import BaseCommand
from django.db import transaction

from biblioteca.models import Capitulo, Obra
from biblioteca.texto import dividir_capitulos, limpar_gutenberg

URL = "https://www.gutenberg.org/cache/epub/{n}/pg{n}.txt"

# Obras brasileiras em domínio público com número confirmado no Projeto Gutenberg (seção em português).
# O texto segue a edição digitalizada, às vezes com a ortografia da época.
CATALOGO = [
    {"gutenberg_id": 55752, "titulo": "Dom Casmurro", "autor": "Machado de Assis", "ano": 1899, "genero": "Romance",
     "cor": "#1F3A5F", "sinopse": "Bento Santiago conta a própria história e a de Capitu, sua amiga de infância e "
     "depois esposa, e deixa ao leitor a pergunta que atravessa gerações: houve ou não traição?"},
    {"gutenberg_id": 54829, "titulo": "Memórias Póstumas de Brás Cubas", "autor": "Machado de Assis", "ano": 1881,
     "genero": "Romance", "cor": "#4A2E2A", "sinopse": "Um defunto autor narra a própria vida com ironia, "
     "comentando sem pudor as vaidades da elite do Rio de Janeiro do século XIX."},
    {"gutenberg_id": 55682, "titulo": "Quincas Borba", "autor": "Machado de Assis", "ano": 1891, "genero": "Romance",
     "cor": "#3D4F2E", "sinopse": "Rubião, professor do interior, herda a fortuna do filósofo Quincas Borba "
     "e vai para a Corte, onde descobre que o mundo nem sempre é dos ingênuos."},
    {"gutenberg_id": 67740, "titulo": "Iracema", "autor": "José de Alencar", "ano": 1865, "genero": "Romance indianista",
     "cor": "#2E5E4E", "sinopse": "A história de amor entre a indígena Iracema e o português Martim, "
     "contada por Alencar como uma lenda sobre a origem do Ceará."},
    {"gutenberg_id": 69187, "titulo": "O Cortiço", "autor": "Aluísio Azevedo", "ano": 1890, "genero": "Romance naturalista",
     "cor": "#6B4423", "sinopse": "No cortiço de João Romão, dezenas de vidas se cruzam. O livro mostra como o "
     "lugar e a pobreza moldam as pessoas no Rio de Janeiro do fim do século XIX."},
    {"gutenberg_id": 67535, "titulo": "Triste Fim de Policarpo Quaresma", "autor": "Lima Barreto", "ano": 1915,
     "genero": "Romance", "cor": "#2F3E66", "sinopse": "O major Quaresma ama o Brasil acima de tudo, e esse "
     "patriotismo sincero o leva a decepções cada vez maiores no início da República."},
    {"gutenberg_id": 74475, "titulo": "A Escrava Isaura", "autor": "Bernardo Guimarães", "ano": 1875, "genero": "Romance",
     "cor": "#5A2D4A", "sinopse": "Isaura, uma mulher escravizada, enfrenta a perseguição de seu senhor. "
     "Um romance que levou a discussão sobre a escravidão para o grande público."},
]


class Command(BaseCommand):
    help = "Cadastra as obras de acesso livre e baixa os textos do Projeto Gutenberg."

    def add_arguments(self, parser):
        parser.add_argument("--forcar", action="store_true", help="Baixa de novo as obras que já têm texto.")
        parser.add_argument("--arquivo", action="append", default=[], metavar="NUMERO=CAMINHO",
                            help="Usa um .txt do seu computador no lugar do download (pode repetir).")

    def handle(self, *args, forcar=False, arquivo=(), **options):
        locais = {}
        for item in arquivo:
            numero, _, caminho = item.partition("=")
            locais[int(numero)] = caminho
        for ordem, dados in enumerate(CATALOGO, start=1):
            obra, _ = Obra.objects.update_or_create(
                gutenberg_id=dados["gutenberg_id"],
                defaults={**{k: v for k, v in dados.items() if k != "gutenberg_id"}, "ordem": ordem,
                          "fonte": f"Projeto Gutenberg nº {dados['gutenberg_id']} (domínio público)"})
            if obra.capitulos.exists() and not forcar and obra.gutenberg_id not in locais:
                self.stdout.write(f"  já tem texto: {obra.titulo}")
                continue
            try:
                bruto = self.ler(obra.gutenberg_id, locais.get(obra.gutenberg_id))
            except Exception as erro:  # sem internet, site fora do ar...: segue com as outras
                self.stdout.write(self.style.WARNING(f"  não consegui baixar {obra.titulo}: {erro}"))
                continue
            capitulos = dividir_capitulos(limpar_gutenberg(bruto))
            with transaction.atomic():
                obra.capitulos.all().delete()
                Capitulo.objects.bulk_create(
                    Capitulo(obra=obra, ordem=n, titulo=titulo, texto=texto)
                    for n, (titulo, texto) in enumerate(capitulos, start=1))
            self.stdout.write(self.style.SUCCESS(f"  {obra.titulo}: {len(capitulos)} capítulos"))

    def ler(self, numero, caminho=None):
        if caminho:
            with open(caminho, encoding="utf-8") as arquivo:
                return arquivo.read()
        pedido = urllib.request.Request(URL.format(n=numero), headers={"User-Agent": "SE-Educa/1.0 (biblioteca escolar)"})
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            return resposta.read().decode("utf-8", errors="replace")
