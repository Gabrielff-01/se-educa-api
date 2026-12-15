"""API da biblioteca de acesso livre.

GET /api/obras/                    estante: obras ativas + onde EU parei em cada uma (sem o texto)
GET /api/obras/ID/                 uma obra, com a lista de capítulos (só os títulos)
GET /api/obras/ID/capitulos/N/     o texto do capítulo N (parágrafos)
GET /api/obras/ID/leitura/         onde eu parei nesta obra (ou capítulo 1, posição 0)
PUT /api/obras/ID/leitura/         salva onde parei {capitulo, posicao (0 a 1)}

Qualquer pessoa logada pode ler; cada uma tem a sua leitura.
"""

from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Capitulo, Leitura, Obra


def leitura_resumo(leitura, total):
    if leitura is None:
        return None
    return {"capitulo": leitura.capitulo, "posicao": round(leitura.posicao, 4), "percentual": leitura.percentual,
            "concluida": leitura.concluida, "total_capitulos": total, "atualizada_em": leitura.atualizada_em}


class ObraSerializer(serializers.ModelSerializer):
    total_capitulos = serializers.IntegerField(read_only=True)
    disponivel = serializers.SerializerMethodField()
    minha_leitura = serializers.SerializerMethodField()

    class Meta:
        model = Obra
        fields = ["id", "titulo", "autor", "ano", "genero", "sinopse", "cor", "capa_url", "fonte",
                  "total_capitulos", "disponivel", "minha_leitura"]

    def get_disponivel(self, obra):
        return obra.total_capitulos > 0

    def get_minha_leitura(self, obra):
        minhas = getattr(obra, "minhas", [])
        return leitura_resumo(minhas[0] if minhas else None, obra.total_capitulos)


class LeituraSerializer(serializers.Serializer):
    capitulo = serializers.IntegerField(min_value=1)
    posicao = serializers.FloatField(min_value=0, max_value=1)


class ObraViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ObraSerializer

    def get_queryset(self):
        return (Obra.objects.filter(ativa=True).annotate(total_capitulos=Count("capitulos"))
                .prefetch_related(Prefetch("leituras", queryset=Leitura.objects.filter(usuario=self.request.user),
                                           to_attr="minhas")))

    def retrieve(self, request, *args, **kwargs):
        obra = self.get_object()
        dados = self.get_serializer(obra).data
        dados["capitulos"] = [{"ordem": c.ordem, "titulo": c.titulo or f"Capítulo {c.ordem}"}
                              for c in obra.capitulos.only("ordem", "titulo")]
        return Response(dados)

    @action(detail=True, methods=["get"], url_path=r"capitulos/(?P<ordem>\d+)")
    def capitulo(self, request, pk=None, ordem=None):
        obra = self.get_object()
        capitulo = get_object_or_404(Capitulo, obra=obra, ordem=int(ordem))
        return Response({"ordem": capitulo.ordem, "titulo": capitulo.titulo or f"Capítulo {capitulo.ordem}",
                         "paragrafos": capitulo.paragrafos(), "total_capitulos": obra.total_capitulos})

    @action(detail=True, methods=["get", "put"])
    def leitura(self, request, pk=None):
        obra = self.get_object()
        total = obra.total_capitulos
        if request.method == "GET":
            leitura = Leitura.objects.filter(usuario=request.user, obra=obra).first()
            return Response(leitura_resumo(leitura, total) or {"capitulo": 1, "posicao": 0, "percentual": 0,
                                                               "concluida": False, "total_capitulos": total,
                                                               "atualizada_em": None})
        entrada = LeituraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        if total == 0:
            raise serializers.ValidationError({"obra": "Esta obra ainda não tem texto."})
        capitulo = min(entrada.validated_data["capitulo"], total)
        posicao = entrada.validated_data["posicao"]
        percentual = round(100 * ((capitulo - 1) + posicao) / total)
        leitura, _ = Leitura.objects.get_or_create(usuario=request.user, obra=obra)
        leitura.capitulo, leitura.posicao = capitulo, posicao
        leitura.percentual = max(0, min(100, percentual))
        # Terminou quando chegou ao fim do último capítulo (e continua "terminada" se voltar para reler).
        leitura.concluida = leitura.concluida or (capitulo == total and posicao >= 0.95)
        if leitura.concluida and capitulo == total and posicao >= 0.95:
            leitura.percentual = 100
        leitura.save()
        return Response(leitura_resumo(leitura, total))
