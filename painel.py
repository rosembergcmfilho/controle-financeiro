"""
Painel web simples para visualizar os lançamentos financeiros.
Lê do mesmo banco SQLite usado pelo bot do Telegram.
"""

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
)

app = Flask(__name__)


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
    total_pendentes_receita = sum(p[2] for p in pendentes if p[3] == "receita")
    total_pendentes_gasto = sum(p[2] for p in pendentes if p[3] == "gasto")

    return render_template(
        "index.html",
        mes_ano=f"{agora.month:02d}/{agora.year}",
        total_mes=total_mes,
        categorias=categorias,
        maior_categoria=maior_categoria,
        lancamentos=lancamentos,
        historico=historico,
        faturas_abertas=faturas_abertas,
        faturas_pagas=faturas_pagas,
        total_faturas_abertas=total_faturas_abertas,
        pendentes=pendentes,
        total_pendentes_receita=total_pendentes_receita,
        total_pendentes_gasto=total_pendentes_gasto,
    )


if __name__ == "__main__":
    init_db()
    import os

    porta = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=porta, debug=False)
