import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction

from www.models import Autor, Comissao, Proposicao, Tramitacao


PARECERES = [
    "Favorável",
    "Contrário",
    "Pela constitucionalidade",
    "Pela inconstitucionalidade",
    "Com emendas",
    "",
]


class Command(BaseCommand):
    help = (
        "Gera tramitações aleatórias (dados de teste) para proposições. "
        "Aditivo por padrão; use --apagar para recomeçar."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--proposicoes", type=int, default=1000,
            help="Número de proposições a tramitar (default 1000).",
        )
        parser.add_argument(
            "--max-por-proposicao", type=int, default=4,
            help="Máximo de tramitações por proposição (default 4).",
        )
        parser.add_argument(
            "--ano-inicio", type=int, default=2025,
            help="Ano inicial das datas de tramitação (default 2025).",
        )
        parser.add_argument(
            "--ano-fim", type=int, default=2026,
            help="Ano final das datas de tramitação (default 2026).",
        )
        parser.add_argument("--seed", type=int, default=None)
        parser.add_argument(
            "--apagar", action="store_true",
            help="Exclui TODAS as tramitações existentes antes de gerar.",
        )

    def handle(self, *args, **options):
        rng = random.Random(options["seed"])
        n_prop = options["proposicoes"]
        max_por = options["max_por_proposicao"]

        comissoes = list(Comissao.objects.filter(ativa=True))
        # Relatores: preferencialmente os deputados atuais (ativo=True).
        relatores = list(Autor.objects.filter(ativo=True))
        if not relatores:
            # Fallback: qualquer autor individual, caso nenhum esteja marcado como ativo.
            relatores = list(Autor.objects.exclude(nome__contains=","))
        if not comissoes or not relatores:
            self.stderr.write("É preciso haver comissões ativas e autores ativos/individuais.")
            return

        if options["apagar"]:
            with transaction.atomic():
                apagadas, _ = Tramitacao.objects.all().delete()
            self.stdout.write(self.style.WARNING(
                f"Removidas {apagadas} tramitações existentes."
            ))

        # Amostra de proposições sem tramitação (para não bagunçar as existentes)
        ids = list(
            Proposicao.objects
            .filter(tramitacoes__isnull=True)
            .values_list("numero", flat=True)
        )
        rng.shuffle(ids)
        selecionados = ids[:n_prop]
        if not selecionados:
            self.stderr.write("Não há proposições disponíveis sem tramitação.")
            return

        proposicoes = list(Proposicao.objects.filter(numero__in=selecionados))

        inicio = date(options["ano_inicio"], 1, 1)
        fim = date(options["ano_fim"], 12, 31)
        hoje = date.today()
        if fim > hoje:
            fim = hoje

        novas = []
        for p in proposicoes:
            qtde = rng.randint(1, max_por)
            comissao_set = rng.sample(
                comissoes, k=min(qtde, len(comissoes))
            )
            # datas em ordem cronológica
            datas = sorted(rng.randint(0, (fim - inicio).days) for _ in range(qtde))
            datas = [inicio + timedelta(days=d) for d in datas]

            for i, (comissao, data_entrada) in enumerate(zip(comissao_set, datas)):
                eh_ultima = (i == qtde - 1)

                # Relator: últimas menos frequentemente (gera "aguardando parecer")
                prob_relator = 0.65 if eh_ultima else 0.9
                relator = rng.choice(relatores) if rng.random() < prob_relator else None

                parecer = ""
                if relator is not None and rng.random() < (0.6 if eh_ultima else 0.8):
                    parecer = rng.choice(PARECERES).upper()

                data_saida = None
                if not eh_ultima:
                    data_saida = data_entrada + timedelta(days=rng.randint(5, 60))
                    if i + 1 < qtde and data_saida >= datas[i + 1]:
                        data_saida = datas[i + 1] - timedelta(days=1)

                observacao = ""
                if rng.random() < 0.1:
                    observacao = rng.choice([
                        "Aguardando parecer do relator.",
                        "Matéria encaminhada para análise.",
                        "Retirado de pauta a pedido.",
                    ])

                novas.append(Tramitacao(
                    proposicao=p,
                    comissao=comissao,
                    data_entrada=data_entrada,
                    data_saida=data_saida,
                    relator=relator,
                    parecer=parecer,
                    observacao=observacao,
                    pedido_vista=(rng.random() < 0.05),
                ))

        with transaction.atomic():
            Tramitacao.objects.bulk_create(novas)

        self.stdout.write(self.style.SUCCESS(
            f"Geradas {len(novas)} tramitações para {len(proposicoes)} proposições "
            f"({len(comissoes)} comissões, {len(relatores)} relatores possíveis)."
        ))
