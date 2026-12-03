"""Mostra como a senha de um usuário está guardada no banco (sem nunca mostrar a senha).

    python manage.py ver_senha aluno1
    python manage.py ver_senha aluno1 --testar     (pede uma senha e confere com o hashlib)

Bom pra apresentação: prova que o banco só tem o hash e que o hashlib confere a senha.
"""

from getpass import getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from contas.senhas import ALGORITMO, conferir, separar


class Command(BaseCommand):
    help = "Mostra o hash guardado de um usuário e, com --testar, confere uma senha usando o hashlib."

    def add_arguments(self, parser):
        parser.add_argument("usuario", help="username (ex.: aluno1)")
        parser.add_argument("--testar", action="store_true", help="pede uma senha e confere com o hash")

    def handle(self, *args, **opcoes):
        Usuario = get_user_model()
        try:
            usuario = Usuario.objects.get(username=opcoes["usuario"])
        except Usuario.DoesNotExist:
            raise CommandError(f"Não existe o usuário {opcoes['usuario']}.")

        guardado = usuario.password
        if not guardado or "$" not in guardado:
            raise CommandError("Esse usuário não tem senha (não consegue entrar com senha).")

        partes = separar(guardado)
        self.stdout.write(f"\nO que está no banco para {usuario.username}:\n  {guardado}\n")
        self.stdout.write(f"  algoritmo ..... {partes['algoritmo']}")
        self.stdout.write(f"  repetições .... {partes['repeticoes']:,}".replace(",", "."))
        self.stdout.write(f"  sal ........... {partes['sal']}")
        self.stdout.write(f"  hash .......... {partes['hash']}\n")
        if partes["algoritmo"] != ALGORITMO:
            self.stdout.write(self.style.WARNING(
                "Essa senha está num formato antigo. No próximo login o Django refaz no formato novo."))
            return
        self.stdout.write("Repare: em lugar nenhum aparece a senha. Não dá pra voltar do hash pra ela.\n")

        if opcoes["testar"]:
            tentativa = getpass("Digite uma senha para conferir (não aparece na tela): ")
            if conferir(tentativa, guardado):
                self.stdout.write(self.style.SUCCESS("Confere! O hashlib chegou no mesmo hash."))
            else:
                self.stdout.write(self.style.ERROR("Não confere: o hash calculado é outro."))
