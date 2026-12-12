import unicodedata

from django.core.management.base import BaseCommand
from django.db import transaction

from www.models import Autor


# Deputados estaduais da ALERJ — 13ª legislatura (2023-2027), composição atual.
# Fonte: Wikipédia / Lista de deputados estaduais do Rio de Janeiro da 13ª legislatura.
DEPUTADOS = [
    ("Marcelo Dino", "M"),
    ("Douglas Ruas", "M"),
    ("Renata Souza", "F"),
    ("Rosenverg Reis", "M"),
    ("Delegado Carlos Augusto", "M"),
    ("Delaroli", "M"),
    ("Thiago Gagliasso", "M"),
    ("Renan Jordy", "M"),
    ("Elika Takimoto", "F"),
    ("Giselle Monteiro", "F"),
    ("Danniel Librelon", "M"),
    ("Jair Bittencourt", "M"),
    ("Filippe Poubel", "M"),
    ("Valdecy da Saúde", "M"),
    ("Samuel Malafaia", "M"),
    ("Flavio Serafini", "M"),
    ("Vinicius Cozzolino", "M"),
    ("Val Ceasa", "M"),
    ("Bruno Dauaire", "M"),
    ("Dani Balbi", "F"),
    ("Renato Machado", "M"),
    ("Tia Ju", "F"),
    ("Fábio Silva", "M"),
    ("Carlos Macedo", "M"),
    ("Martha Rocha", "F"),
    ("Lucinha", "F"),
    ("Brazão", "M"),
    ("Índia Armelau", "F"),
    ("Verônica Lima", "F"),
    ("Carlos Minc", "M"),
    ("Lilian Behring", "F"),
    ("Renato Miranda", "M"),
    ("Gustavo Tutuca", "M"),
    ("André Corrêa", "M"),
    ("Anderson Moraes", "M"),
    ("Márcio Gualberto", "M"),
    ("Rafael Nobre", "M"),
    ("Zeidan", "M"),
    ("Alexandre Knoploch", "M"),
    ("Dani Monteiro", "F"),
    ("Célia Jordão", "F"),
    ("Claudio Caiado", "M"),
    ("Rodrigo Amorim", "M"),
    ("Felipinho Ravis", "M"),
    ("Marina do MST", "F"),
    ("Doutor Deodalto", "M"),
    ("Sarah Poncio", "F"),
    ("Pedro Ricardo", "M"),
    ("Vitor Júnior", "M"),
    ("Dionisio Lins", "M"),
    ("Carlinhos BNH", "M"),
    ("Guilherme Schleder", "M"),
    ("Alan Lopes", "M"),
    ("Rafael Picciani", "M"),
    ("Luiz Paulo", "M"),
    ("Franciane Motta", "F"),
    ("Filipe Soares", "M"),
    ("Chico Machado", "M"),
    ("Jorge Felippe Neto", "M"),
    ("Munir Neto", "M"),
    ("Carla Machado", "F"),
    ("Sérgio Fernandes", "M"),
    ("Giovani Ratinho", "M"),
    ("Wellington José", "M"),
    ("Julio Rocha", "M"),
    ("Arthur Monteiro", "M"),
    ("Professor Josemar", "M"),
    ("Jari Oliveira", "M"),
    ("Yuri Moura", "M"),
    ("Fred Pacheco Banda Dom", "M"),
]


TITULOS = {"DOUTOR", "DR", "DRA", "DR.", "PROFESSOR", "PROF", "PROFA", "PROF.", "DEPUTADO", "DEP"}


def normalizar(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.upper().replace(".", "").strip()


def chave(nome):
    """Chave de comparação: normalizada e sem títulos iniciais."""
    tokens = normalizar(nome).split()
    while tokens and tokens[0] in TITULOS:
        tokens = tokens[1:]
    return " ".join(tokens)


class Command(BaseCommand):
    help = "Normaliza a tabela Autor: cria/mantém os 70 deputados atuais como registros individuais (ativo=True)."

    def handle(self, *args, **options):
        individuais = list(Autor.objects.exclude(nome__contains=","))
        # índice: chave -> lista de autores individuais candidatos
        por_chave = {}
        for a in individuais:
            por_chave.setdefault(chave(a.nome), []).append(a)

        criados = 0
        reutilizados = 0

        with transaction.atomic():
            # 1) Marca todos como inativos
            Autor.objects.update(ativo=False)

            # 2) Garante um registro individual ativo por deputado
            for nome, sexo in DEPUTADOS:
                ck = chave(nome)
                candidato = None

                # match exato pela chave
                if ck in por_chave and por_chave[ck]:
                    candidato = por_chave[ck].pop(0)
                else:
                    # match solto: chave contida/contém, usando o último token
                    ultimo = ck.split()[-1]
                    for ch, lst in por_chave.items():
                        if not lst:
                            continue
                        if ck in ch or ch in ck or (ultimo and ultimo in ch):
                            candidato = lst.pop(0)
                            break

                if candidato:
                    candidato.nome = nome
                    candidato.sexo = sexo
                    candidato.ativo = True
                    candidato.save(update_fields=["nome", "sexo", "ativo"])
                    reutilizados += 1
                else:
                    Autor.objects.create(nome=nome, sexo=sexo, ativo=True)
                    criados += 1

        total_ativos = Autor.objects.filter(ativo=True).count()
        self.stdout.write(self.style.SUCCESS(
            f"Normalização concluída: {reutilizados} reutilizados, {criados} criados. "
            f"Autores ativos agora: {total_ativos}."
        ))
