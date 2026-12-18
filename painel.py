"""
Painel web simples para visualizar os lançamentos financeiros.
Lê do mesmo banco SQLite usado pelo bot do Telegram.
"""

import os
import calendar
from collections import OrderedDict
from datetime import datetime, timezone
from flask import Flask, render_template

from db import (
    init_db,
    resumo_mes_todos,
    ultimos_lancamentos,
    historico_mensal,
    listar_faturas_abertas_todos,
    listar_faturas_pagas_todos,
    listar_pendentes_todos,
    obter_saldo_todos,
)

app = Flask(__name__)

MESES_PT = [
    "", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


def _rotulo_mes(mes_referencia: str) -> str:
    """'2026-12' -> 'Dezembro/2026'"""
    try:
        ano, mes = mes_referencia.split("-")
        return f"{MESES_PT[int(mes)]}/{ano}"
    except (ValueError, IndexError):
        return mes_referencia


def _agrupar_faturas_por_mes(faturas_abertas):
    """
    Agrupa a lista plana de faturas abertas (nome_cartao, mes_ref, total, id)
    em abas por mês de referência, na ordem em que os meses aparecem
    (já vem ordenado por mes_referencia do banco).
    Retorna uma lista de dicts: [{mes_referencia, rotulo, faturas, total}, ...]
    """
    grupos = OrderedDict()
    for nome_cartao, mes_ref, total, fatura_id in faturas_abertas:
        if mes_ref not in grupos:
            grupos[mes_ref] = []
        grupos[mes_ref].append((nome_cartao, total, fatura_id))

    resultado = []
    for mes_ref, faturas in grupos.items():
        resultado.append(
            {
                "mes_referencia": mes_ref,
                "rotulo": _rotulo_mes(mes_ref),
                "faturas": faturas,
                "total": sum(f[1] for f in faturas),
            }
        )
    return resultado


@app.route("/")
def index():
    agora = datetime.now(timezone.utc)
    total_mes, categorias = resumo_mes_todos(agora.year, agora.month)
    lancamentos = ultimos_lancamentos(limite=30)
    historico = historico_mensal(meses=6)
    faturas_abertas = listar_faturas_abertas_todos()
    faturas_pagas = listar_faturas_pagas_todos(limite=12)
    pendentes = listar_pendentes_todos()

    maior_categoria = categorias[0][0] if categorias else "—"
    total_faturas_abertas = sum(f[2] for f in faturas_abertas)

    pendentes_receita = [p for p in pendentes if p[3] == "receita"]
    pendentes_gasto = [p for p in pendentes if p[3] == "gasto"]
    total_pendentes_receita = sum(p[2] for p in pendentes_receita)
    total_pendentes_gasto = sum(p[2] for p in pendentes_gasto)

    abas_faturas = _agrupar_faturas_por_mes(faturas_abertas)
    saldo_atual = obter_saldo_todos()

    # Saldo previsto ao fim do mês:
    # saldo atual + receitas pendentes do mês - gastos fixos pendentes do mês
    # - faturas de cartão do mês corrente que ainda estão em aberto (não pagas)
    mes_referencia_atual = f"{agora.year:04d}-{agora.month:02d}"
    total_faturas_mes_atual = sum(
        f[2] for f in faturas_abertas if f[1] == mes_referencia_atual
    )
    saldo_previsto = (
        saldo_atual
        + total_pendentes_receita
        - total_pendentes_gasto
        - total_faturas_mes_atual
    )

    return render_template(
        "index.html",
        mes_ano=f"{agora.month:02d}/{agora.year}",
        saldo_atual=saldo_atual,
        saldo_previsto=saldo_previsto,
        total_faturas_mes_atual=total_faturas_mes_atual,
        total_mes=total_mes,
        categorias=categorias,
        maior_categoria=maior_categoria,
        lancamentos=lancamentos,
        historico=historico,
        abas_faturas=abas_faturas,
        faturas_pagas=faturas_pagas,
        total_faturas_abertas=total_faturas_abertas,
        pendentes_receita=pendentes_receita,
        pendentes_gasto=pendentes_gasto,
        total_pendentes_receita=total_pendentes_receita,
        total_pendentes_gasto=total_pendentes_gasto,
    )


if __name__ == "__main__":
    init_db()

    porta = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=porta, debug=False)
