from django.contrib import admin

from .models import Capitulo, Leitura, Obra


class CapituloInline(admin.TabularInline):
    model = Capitulo
    extra = 0
    fields = ["ordem", "titulo"]
    show_change_link = True


@admin.register(Obra)
class ObraAdmin(admin.ModelAdmin):
    list_display = ["titulo", "autor", "ano", "ativa", "ordem"]
    list_editable = ["ativa", "ordem"]
    search_fields = ["titulo", "autor"]
    inlines = [CapituloInline]


@admin.register(Capitulo)
class CapituloAdmin(admin.ModelAdmin):
    list_display = ["obra", "ordem", "titulo"]
    list_filter = ["obra"]


@admin.register(Leitura)
class LeituraAdmin(admin.ModelAdmin):
    list_display = ["usuario", "obra", "capitulo", "percentual", "concluida", "atualizada_em"]
    list_filter = ["obra", "concluida"]
