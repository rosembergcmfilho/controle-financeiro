"""
Painel web simples para visualizar os lançamentos financeiros.
Lê do mesmo banco SQLite usado pelo bot do Telegram.
"""

from datetime import datetime, timezone
from flask import Flask, render_template

from db import init_db, resumo_mes_todos, ultimos_lancamentos, historico_mensal

app = Flask(__name__)


@app.route("/")
def index():
    agora = datetime.now(timezone.utc)
    total_mes, categorias = resumo_mes_todos(agora.year, agora.month)
    lancamentos = ultimos_lancamentos(limite=30)
    historico = historico_mensal(meses=6)

    maior_categoria = categorias[0][0] if categorias else "—"

    return render_template(
        "index.html",
        mes_ano=f"{agora.month:02d}/{agora.year}",
        total_mes=total_mes,
        categorias=categorias,
        maior_categoria=maior_categoria,
        lancamentos=lancamentos,
        historico=historico,
    )


if __name__ == "__main__":
    init_db()
    import os

    porta = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=porta, debug=False)
