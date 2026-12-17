"""
Painel web simples para visualizar os lançamentos financeiros.
Lê do mesmo banco SQLite usado pelo bot do Telegram.
"""

import os
from datetime import datetime, timezone
from flask import Flask, render_template, request

import db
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

# Token temporário só pra acionar o seed de dados reais uma única vez em
# produção, via /admin/seed?token=... . Remova esta rota e a variável
# SEED_TOKEN do Render depois de usar.
SEED_TOKEN = os.environ.get("SEED_TOKEN", "")
SEED_CHAT_ID_ENV = os.environ.get("SEED_CHAT_ID", "0")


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


@app.route("/admin/seed")
def admin_seed():
    """
    Rota temporária pra popular o banco de produção com os dados financeiros
    reais do Berg, uma única vez. Protegida por token (SEED_TOKEN) e usa o
    chat_id definido em SEED_CHAT_ID. Remover depois de usar.
    """
    token = request.args.get("token", "")
    if not SEED_TOKEN or token != SEED_TOKEN:
        return "Não autorizado.", 403

    chat_id = int(SEED_CHAT_ID_ENV or 0)
    if chat_id == 0:
        return "SEED_CHAT_ID não configurado.", 400

    from seed_logic import already_seeded, rodar_seed

    init_db()

    if already_seeded(chat_id):
        return (
            f"<pre>AVISO: chat_id {chat_id} já tem cartões cadastrados — "
            "nada foi feito, para não duplicar dados.</pre>"
        )

    log = rodar_seed(chat_id)
    return f"<pre>{log}</pre>"


if __name__ == "__main__":
    init_db()

    porta = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=porta, debug=False)
