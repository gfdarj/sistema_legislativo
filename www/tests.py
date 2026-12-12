from datetime import date, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from www.forms import ProposicaoForm, ReuniaoForm, TramitacaoForm
from www.models import (
    Autor,
    Comissao,
    Proposicao,
    Reuniao,
    TipoProposicao,
    Tramitacao,
)
from www.views import _comissao_permitida

User = get_user_model()


class BaseTestCase(TestCase):
    """Cria os dados básicos usados pela maioria dos testes."""

    def setUp(self):
        self.comissao = Comissao.objects.create(sigla="CCJ", nome="Comissão de Constituição e Justiça")
        self.outra_comissao = Comissao.objects.create(sigla="CFFC", nome="Comissão de Fiscalização")

        self.tipo_pl = TipoProposicao.objects.create(sigla="PL", nome="Projeto de Lei")

        self.autor = Autor.objects.create(nome="Autor Um", sexo="M")
        self.outro_autor = Autor.objects.create(nome="Autor Dois", sexo="F")

        self.superuser = User.objects.create_superuser("admin", "admin@example.com", "pass")
        self.usuario = User.objects.create_user("usuario", "u@example.com", "pass")
        self.usuario.perfil.comissao_padrao = self.comissao
        self.usuario.perfil.save()

        self.outro_usuario = User.objects.create_user("outro", "o@example.com", "pass")
        self.outro_usuario.perfil.comissao_padrao = self.outra_comissao
        self.outro_usuario.perfil.save()


class ReuniaoModelTests(BaseTestCase):
    def test_save_preenche_ano_a_partir_da_data(self):
        reuniao = Reuniao.objects.create(
            comissao=self.comissao,
            tipo="ORDINÁRIA",
            numero=1,
            data=date(2025, 3, 10),
            hora=time(9, 0),
        )
        self.assertEqual(reuniao.ano, 2025)

    def test_unicidade_ordem_comissao_ano_no_banco(self):
        Reuniao.objects.create(
            comissao=self.comissao,
            tipo="ORDINÁRIA",
            numero=1,
            data=date(2025, 3, 10),
            hora=time(9, 0),
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Reuniao.objects.create(
                    comissao=self.comissao,
                    tipo="EXTRAORDINÁRIA",
                    numero=1,
                    data=date(2025, 6, 20),
                    hora=time(9, 0),
                )

    def test_mesma_ordem_em_anos_diferentes_eh_permitida(self):
        Reuniao.objects.create(
            comissao=self.comissao, tipo="ORDINÁRIA", numero=1,
            data=date(2025, 3, 10), hora=time(9, 0),
        )
        Reuniao.objects.create(
            comissao=self.comissao, tipo="ORDINÁRIA", numero=1,
            data=date(2026, 3, 10), hora=time(9, 0),
        )
        self.assertEqual(Reuniao.objects.count(), 2)


class TramitacaoModelTests(BaseTestCase):
    def test_parecer_eh_salvo_em_maiusculas(self):
        proposicao = Proposicao.objects.create(
            tipo=self.tipo_pl,
            numero="1",
            numero_formatado="PL 1/2025",
            ementa="Ementa",
            data_publicacao=date(2025, 1, 1),
        )
        tramitacao = Tramitacao.objects.create(
            proposicao=proposicao,
            comissao=self.comissao,
            data_entrada=date(2025, 1, 1),
            parecer="favorável",
        )
        self.assertEqual(tramitacao.parecer, "FAVORÁVEL")


class PermissaoComissaoTests(BaseTestCase):
    def test_superusuario_pode_escrever_em_qualquer_comissao(self):
        self.assertTrue(_comissao_permitida(self.superuser, self.outra_comissao))

    def test_usuario_so_pode_escrever_na_propria_comissao(self):
        self.assertTrue(_comissao_permitida(self.usuario, self.comissao))
        self.assertFalse(_comissao_permitida(self.usuario, self.outra_comissao))


class FormTests(BaseTestCase):
    def test_proposicao_form_valido(self):
        form = ProposicaoForm(data={
            "tipo": self.tipo_pl.id,
            "numero": "1",
            "numero_formatado": "PL 1/2025",
            "ementa": "Ementa de teste",
            "data_publicacao": "2025-01-01",
            "autores": [self.autor.id],
            "link_proposicao": "",
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_reuniao_form_rejeita_ordem_duplicada(self):
        Reuniao.objects.create(
            comissao=self.comissao, tipo="ORDINÁRIA", numero=1,
            data=date(2025, 3, 10), hora=time(9, 0),
        )
        form = ReuniaoForm(data={
            "comissao": self.comissao.id,
            "tipo": "ORDINÁRIA",
            "numero": 1,
            "data": "2025-06-20",
            "hora": "10:00",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("numero", form.errors)

    def test_tramitacao_form_rejeita_reuniao_de_outra_comissao(self):
        reuniao_outra = Reuniao.objects.create(
            comissao=self.outra_comissao, tipo="ORDINÁRIA", numero=1,
            data=date(2025, 3, 10), hora=time(9, 0),
        )
        form = TramitacaoForm(data={
            "comissao": self.comissao.id,
            "data_entrada": "2025-01-01",
            "reuniao": reuniao_outra.id,
        })
        self.assertFalse(form.is_valid())
        self.assertIn("reuniao", form.errors)


class AguardandoParecerFilterTests(BaseTestCase):
    def _proposicao(self, numero):
        return Proposicao.objects.create(
            tipo=self.tipo_pl,
            numero=numero,
            numero_formatado=f"PL {numero}/2025",
            ementa="Ementa",
            data_publicacao=date(2025, 1, 1),
        )

    def test_considera_apenas_a_ultima_tramitacao(self):
        # P1: tramitação antiga COM relator, última SEM relator -> deve aparecer
        p1 = self._proposicao("1")
        Tramitacao.objects.create(
            proposicao=p1, comissao=self.comissao,
            data_entrada=date(2025, 1, 1), relator=self.autor,
        )
        Tramitacao.objects.create(
            proposicao=p1, comissao=self.comissao,
            data_entrada=date(2025, 2, 1), relator=None,
        )

        # P2: última tramitação COM relator -> não deve aparecer
        p2 = self._proposicao("2")
        Tramitacao.objects.create(
            proposicao=p2, comissao=self.comissao,
            data_entrada=date(2025, 1, 1), relator=self.autor,
        )

        # P3: sem tramitação -> não deve aparecer
        self._proposicao("3")

        self.client.force_login(self.superuser)
        response = self.client.get(reverse("proposicao_list"), {"aguardando_parecer": "1"})

        numeros = [p.numero for p in response.context["object_list"]]
        self.assertIn("1", numeros)
        self.assertNotIn("2", numeros)
        self.assertNotIn("3", numeros)


class RotasProposicaoTests(BaseTestCase):
    def test_conversor_str_aceita_numero_nao_numerico(self):
        url = reverse("tramitacao_list", kwargs={"proposicao_id": "PL-123"})
        self.assertIn("PL-123", url)


class TramitacaoPDFPermissionTests(BaseTestCase):
    def _proposicao(self):
        return Proposicao.objects.create(
            tipo=self.tipo_pl,
            numero="1",
            numero_formatado="PL 1/2025",
            ementa="Ementa",
            data_publicacao=date(2025, 1, 1),
        )

    def _tramitacao(self):
        return Tramitacao.objects.create(
            proposicao=self._proposicao(),
            comissao=self.comissao,
            data_entrada=date(2025, 1, 1),
        )

    def test_usuario_de_outra_comissao_recebe_404(self):
        tramitacao = self._tramitacao()
        self.client.force_login(self.outro_usuario)
        response = self.client.get(reverse("tramitacao_pdf", kwargs={"pk": tramitacao.pk}))
        self.assertEqual(response.status_code, 404)

    @patch("www.views.HTML")
    def test_usuario_da_comissao_gera_pdf(self, mock_html):
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 fake"
        tramitacao = self._tramitacao()
        self.client.force_login(self.usuario)
        response = self.client.get(reverse("tramitacao_pdf", kwargs={"pk": tramitacao.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")


class ReuniaoWritePermissionTests(BaseTestCase):
    def _reuniao(self):
        return Reuniao.objects.create(
            comissao=self.comissao, tipo="ORDINÁRIA", numero=1,
            data=date(2025, 3, 10), hora=time(9, 0),
        )

    def test_outro_usuario_nao_edita(self):
        reuniao = self._reuniao()
        self.client.force_login(self.outro_usuario)
        response = self.client.get(reverse("reuniao_update", kwargs={"pk": reuniao.pk}))
        self.assertEqual(response.status_code, 404)

    def test_outro_usuario_nao_exclui(self):
        reuniao = self._reuniao()
        self.client.force_login(self.outro_usuario)
        response = self.client.get(reverse("reuniao_delete", kwargs={"pk": reuniao.pk}))
        self.assertEqual(response.status_code, 404)

    def test_usuario_da_comissao_edita(self):
        reuniao = self._reuniao()
        self.client.force_login(self.usuario)
        response = self.client.get(reverse("reuniao_update", kwargs={"pk": reuniao.pk}))
        self.assertEqual(response.status_code, 200)

    def test_form_de_criacao_restringe_comissao(self):
        self.client.force_login(self.usuario)
        response = self.client.get(reverse("reuniao_create"))
        queryset = response.context["form"].fields["comissao"].queryset
        self.assertEqual(list(queryset), [self.comissao])
