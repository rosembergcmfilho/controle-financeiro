"""
Camada de acesso ao banco de dados SQLite.
Guarda os lançamentos financeiros e oferece funções de consulta usadas
tanto pelo bot do Telegram quanto pelo painel web.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

DB_PATH = "financeiro.db"


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS lancamentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                valor REAL NOT NULL,
                categoria TEXT NOT NULL,
                descricao TEXT,
                tipo TEXT NOT NULL DEFAULT 'gasto',
                criado_em TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS categorias (
                nome TEXT PRIMARY KEY,
                palavras_chave TEXT NOT NULL
            )
            """
        )
        conn.commit()
        _seed_categorias(conn)


def _seed_categorias(conn):
    existentes = conn.execute("SELECT COUNT(*) FROM categorias").fetchone()[0]
    if existentes > 0:
        return
    padrao = [
        ("Alimentação", "mercado,supermercado,feira,restaurante,ifood,lanche,padaria,almoco,almoço,janta,comida"),
        ("Contas", "luz,energia,agua,água,internet,telefone,celular,condominio,condomínio,aluguel,gas,gás,boleto"),
        ("Transporte", "uber,combustivel,combustível,gasolina,onibus,ônibus,metro,metrô,passagem,99,estacionamento"),
        ("Saúde", "farmacia,farmácia,remedio,remédio,medico,médico,consulta,plano de saude,plano de saúde,academia"),
        ("Lazer", "cinema,bar,show,viagem,streaming,netflix,spotify,jogo,passeio"),
        ("Educação", "curso,livro,faculdade,mensalidade,material escolar"),
        ("Renda", "salario,salário,pix recebido,freela,freelance,pagamento recebido"),
        ("Outros", ""),
    ]
    conn.executemany(
        "INSERT INTO categorias (nome, palavras_chave) VALUES (?, ?)", padrao
    )
    conn.commit()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


def listar_categorias():
    with get_conn() as conn:
        rows = conn.execute("SELECT nome, palavras_chave FROM categorias").fetchall()
    return [(nome, chaves.split(",") if chaves else []) for nome, chaves in rows]


def inserir_lancamento(chat_id: int, valor: float, categoria: str, descricao: str, tipo: str = "gasto"):
    agora = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO lancamentos (chat_id, valor, categoria, descricao, tipo, criado_em)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (chat_id, valor, categoria, descricao, tipo, agora),
        )
        conn.commit()


def resumo_mes(chat_id: int, ano: int, mes: int):
    prefixo = f"{ano:04d}-{mes:02d}"
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT categoria, SUM(valor) as total
            FROM lancamentos
            WHERE chat_id = ? AND tipo = 'gasto' AND substr(criado_em, 1, 7) = ?
            GROUP BY categoria
            ORDER BY total DESC
            """,
            (chat_id, prefixo),
        ).fetchall()
    total_geral = sum(r[1] for r in rows)
    return total_geral, rows


def ultimos_lancamentos(chat_id: int = None, limite: int = 50):
    with get_conn() as conn:
        if chat_id is None:
            rows = conn.execute(
                """
                SELECT id, valor, categoria, descricao, tipo, criado_em
                FROM lancamentos ORDER BY id DESC LIMIT ?
                """,
                (limite,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, valor, categoria, descricao, tipo, criado_em
                FROM lancamentos WHERE chat_id = ? ORDER BY id DESC LIMIT ?
                """,
                (chat_id, limite),
            ).fetchall()
    return rows


def resumo_mes_todos(ano: int, mes: int):
    """Resumo agregando todos os chats (uso simples/pessoal)."""
    prefixo = f"{ano:04d}-{mes:02d}"
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT categoria, SUM(valor) as total
            FROM lancamentos
            WHERE tipo = 'gasto' AND substr(criado_em, 1, 7) = ?
            GROUP BY categoria
            ORDER BY total DESC
            """,
            (prefixo,),
        ).fetchall()
    total_geral = sum(r[1] for r in rows)
    return total_geral, rows


def historico_mensal(meses: int = 6):
    """Total gasto por mês, últimos N meses (todos os chats)."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT substr(criado_em, 1, 7) as mes, SUM(valor) as total
            FROM lancamentos
            WHERE tipo = 'gasto'
            GROUP BY mes
            ORDER BY mes DESC
            LIMIT ?
            """,
            (meses,),
        ).fetchall()
    return list(reversed(rows))


def deletar_lancamento(lancamento_id: int, chat_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM lancamentos WHERE id = ? AND chat_id = ?",
            (lancamento_id, chat_id),
        )
        conn.commit()
        return cur.rowcount > 0
