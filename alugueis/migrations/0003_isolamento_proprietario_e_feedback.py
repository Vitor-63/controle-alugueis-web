import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import alugueis.validators


def atribuir_proprietario_padrao(apps, schema_editor):
    """Vincula registros legados ao primeiro usuário existente para não deixar dados órfãos."""
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Imovel = apps.get_model("alugueis", "Imovel")
    Pessoa = apps.get_model("alugueis", "Pessoa")

    if not Imovel.objects.filter(proprietario__isnull=True).exists() and not Pessoa.objects.filter(
        proprietario__isnull=True
    ).exists():
        return

    dono_padrao = (
        User.objects.filter(is_superuser=True).order_by("id").first()
        or User.objects.order_by("id").first()
    )
    if dono_padrao is None:
        return
    Imovel.objects.filter(proprietario__isnull=True).update(proprietario=dono_padrao)
    Pessoa.objects.filter(proprietario__isnull=True).update(proprietario=dono_padrao)


class Migration(migrations.Migration):

    dependencies = [
        ("alugueis", "0002_alter_contrato_dia_vencimento_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="imovel",
            name="proprietario",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="imoveis",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="pessoa",
            name="proprietario",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="pessoas",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.CreateModel(
            name="Feedback",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("mensagem", models.TextField(max_length=1000)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                (
                    "usuario",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="feedbacks",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-criado_em"],
            },
        ),
        migrations.RunPython(atribuir_proprietario_padrao, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="imovel",
            name="proprietario",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="imoveis",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="pessoa",
            name="proprietario",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="pessoas",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="pessoa",
            name="cpf",
            field=models.CharField(
                help_text="Informe com ou sem pontuação (ex.: 000.000.000-00).",
                max_length=11,
                validators=[alugueis.validators.validar_cpf],
                verbose_name="CPF",
            ),
        ),
        migrations.AddConstraint(
            model_name="pessoa",
            constraint=models.UniqueConstraint(
                fields=("proprietario", "cpf"),
                name="cpf_unico_por_proprietario",
            ),
        ),
    ]
