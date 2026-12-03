from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenBlacklistView, TokenObtainPairView, TokenRefreshView

from .serializers import LoginSerializer, UsuarioSerializer


class LoginView(TokenObtainPairView):
    """POST /api/auth/login/ com {"username": "...", "password": "..."}.

    A senha vai no CORPO do pedido (nunca no endereço) e o Django confere com o hash guardado
    (contas/senhas.py). Limite de 10 tentativas por minuto pra atrapalhar quem tenta adivinhar.
    """

    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class RenovarView(TokenRefreshView):
    """POST /api/auth/refresh/ com {"refresh": "..."}: devolve um crachá de acesso novo.

    Recusa o de renovação vencido (mais de 8 horas) ou cancelado no botão Sair.
    """


class SairView(TokenBlacklistView):
    """POST /api/auth/sair/ com {"refresh": "..."}: cancela o crachá de renovação.

    Depois disso, mesmo quem tiver copiado esse crachá não consegue mais renovar o acesso.
    """


class EuView(APIView):
    """GET /api/auth/eu/: devolve quem é o dono do token.

    O React chama ao abrir o site: se o crachá guardado no navegador não vale mais,
    a resposta é 401 e ele volta pro login.
    """

    def get(self, request):
        return Response(UsuarioSerializer(request.user).data)
