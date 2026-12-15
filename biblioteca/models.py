"""Biblioteca de acesso livre: obras em domínio público que o aluno lê dentro do SE Educa.

Diferente do MEC Livros (que abre fora do sistema, com a conta gov.br), aqui o texto fica guardado
no nosso banco. Por isso o SE Educa consegue salvar onde cada pessoa parou de ler.

- Obra: título, autor, ano, sinopse e a cor da capa (a capa é desenhada no app a partir dela).
- Capitulo: o texto da obra dividido em partes, para o celular carregar um pedaço de cada vez.
- Leitura: onde a pessoa parou (capítulo e posição dentro dele) e se já terminou.

Os textos entram pelo comando "python manage.py importar_obras" (baixa do Projeto Gutenberg).
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models


class Obra(models.Model):
    titulo = models.CharField(verbose_name="título", max_length=150)
    autor = models.CharField(verbose_name="autor", max_length=120)
    ano = models.PositiveSmallIntegerField(verbose_name="ano de publicação", null=True, blank=True)
    genero = models.CharField(verbose_name="gênero", max_length=60, blank=True, help_text="Ex.: Romance")
    sinopse = models.TextField(verbose_name="sinopse", blank=True)
    cor = models.CharField(verbose_name="cor da capa", max_length=7, default="#1F4E79",
                           validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use uma cor no formato #RRGGBB.")])
    capa_url = models.URLField(verbose_name="imagem da capa", blank=True,
                               help_text="Opcional. Em branco, o app desenha a capa com o título, o autor e a cor.")
    gutenberg_id = models.PositiveIntegerField(verbose_name="número no Projeto Gutenberg", null=True, blank=True, unique=True)
    fonte = models.CharField(verbose_name="fonte do texto", max_length=120, blank=True)
    ativa = models.BooleanField(verbose_name="aparece no app", default=True)
    ordem = models.PositiveSmallIntegerField(verbose_name="ordem na estante", default=0)

    class Meta:
        ordering = ["ordem", "titulo"]
        verbose_name = "obra"
        verbose_name_plural = "obras"

    def __str__(self):
        return f"{self.titulo} ({self.autor})"


class Capitulo(models.Model):
    obra = models.ForeignKey(Obra, verbose_name="obra", on_delete=models.CASCADE, related_name="capitulos")
    ordem = models.PositiveIntegerField(verbose_name="ordem", validators=[MinValueValidator(1)])
    titulo = models.CharField(verbose_name="título", max_length=200, blank=True)
    texto = models.TextField(verbose_name="texto", help_text="Parágrafos separados por uma linha em branco.")

    class Meta:
        ordering = ["obra", "ordem"]
        verbose_name = "capítulo"
        verbose_name_plural = "capítulos"
        constraints = [models.UniqueConstraint(fields=["obra", "ordem"], name="capitulo_unico_por_obra")]

    def __str__(self):
        return f"{self.obra.titulo} · {self.titulo or self.ordem}"

    def paragrafos(self):
        return [p.strip() for p in self.texto.split("\n\n") if p.strip()]


class Leitura(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="leitor", on_delete=models.CASCADE, related_name="leituras")
    obra = models.ForeignKey(Obra, verbose_name="obra", on_delete=models.CASCADE, related_name="leituras")
    capitulo = models.PositiveIntegerField(verbose_name="capítulo", default=1, validators=[MinValueValidator(1)])
    posicao = models.FloatField(verbose_name="posição no capítulo", default=0,
                                validators=[MinValueValidator(0), MaxValueValidator(1)],
                                help_text="0 = começo do capítulo, 1 = fim.")
    percentual = models.PositiveSmallIntegerField(verbose_name="lido (%)", default=0, validators=[MaxValueValidator(100)])
    concluida = models.BooleanField(verbose_name="terminou", default=False)
    iniciada_em = models.DateTimeField(verbose_name="começou em", auto_now_add=True)
    atualizada_em = models.DateTimeField(verbose_name="última leitura", auto_now=True)

    class Meta:
        ordering = ["-atualizada_em"]
        verbose_name = "leitura"
        verbose_name_plural = "leituras"
        constraints = [models.UniqueConstraint(fields=["usuario", "obra"], name="uma_leitura_por_obra")]

    def __str__(self):
        return f"{self.usuario} · {self.obra.titulo} ({self.percentual}%)"
