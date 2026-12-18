"""
Camada de acesso ao banco de dados Postgres (Neon).
Guarda os lançamentos financeiros e oferece funções de consulta usadas
tanto pelo bot do Telegram quanto pelo painel web.

Usa a variável de ambiente DATABASE_URL para conectar (formato padrão
postgres://usuario:senha@host/banco?sslmode=require, como o Neon fornece).
"""

import calendar
import os
from contextlib import contextmanager
from datetime import date, datetime, timezone

import psycopg2
import psycopg2.errors

DATABASE_URL = os.environ.get("DATABASE_URL", "")


def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS cartoes (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    nome TEXT NOT NULL,
                    dia_fechamento INTEGER NOT NULL,
                    UNIQUE(chat_id, nome)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS faturas (
                    id SERIAL PRIMARY KEY,
                    cartao_id INTEGER NOT NULL REFERENCES cartoes(id),
                    mes_referencia TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'aberta',
                    data_pagamento TEXT,
                    UNIQUE(cartao_id, mes_referencia)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS lancamentos (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    valor REAL NOT NULL,
                    categoria TEXT NOT NULL,
                    descricao TEXT,
                    tipo TEXT NOT NULL DEFAULT 'gasto',
                    criado_em TEXT NOT NULL,
                    fatura_id INTEGER REFERENCES faturas(id),
                    parcela_atual INTEGER,
                    parcela_total INTEGER,
                    grupo_parcela_id TEXT
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS categorias (
                    nome TEXT PRIMARY KEY,
                    palavras_chave TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS recorrentes (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    nome TEXT NOT NULL,
                    valor REAL NOT NULL,
                    dia INTEGER NOT NULL,
                    tipo TEXT NOT NULL,
                    categoria TEXT NOT NULL DEFAULT 'Outros',
                    ativo INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS pendentes (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    recorrente_id INTEGER REFERENCES recorrentes(id),
                    nome TEXT NOT NULL,
                    valor REAL NOT NULL,
                    categoria TEXT NOT NULL DEFAULT 'Outros',
                    tipo TEXT NOT NULL,
                    mes_referencia TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pendente',
                    criado_em TEXT NOT NULL,
                    confirmado_em TEXT,
                    UNIQUE(recorrente_id, mes_referencia)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS saldo (
                    chat_id BIGINT PRIMARY KEY,
                    valor REAL NOT NULL DEFAULT 0,
                    atualizado_em TEXT
                )
                """
            )
        conn.commit()
        _seed_categorias(conn)


def _seed_categorias(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM categorias")
        existentes = cur.fetchone()[0]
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
        cur.executemany(
            "INSERT INTO categorias (nome, palavras_chave) VALUES (%s, %s)", padrao
        )
    conn.commit()


@contextmanager
def get_conn():
    """
    Conexão Postgres por chamada (simples e seguro para o volume desse app).
    Em caso de exceção, desfaz a transação em aberto antes de fechar, para
    não deixar a conexão "pendurada" numa transação com erro.
    """
    conn = psycopg2.connect(DATABASE_URL)
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_categorias():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT nome, palavras_chave FROM categorias")
            rows = cur.fetchall()
    return [(nome, chaves.split(",") if chaves else []) for nome, chaves in rows]


def inserir_lancamento(chat_id: int, valor: float, categoria: str, descricao: str, tipo: str = "gasto"):
    agora = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO lancamentos (chat_id, valor, categoria, descricao, tipo, criado_em)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (chat_id, valor, categoria, descricao, tipo, agora),
            )
        conn.commit()


def resumo_mes(chat_id: int, ano: int, mes: int):
    """
    Mesmo ajuste de resumo_mes_todos: usa o mês de referência da fatura
    (quando o lançamento é de cartão) em vez da data de criação do registro,
    para que parcelas futuras não contem como gasto do mês atual.
    """
    prefixo = f"{ano:04d}-{mes:02d}"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.categoria, SUM(l.valor) as total
                FROM lancamentos l
                LEFT JOIN faturas f ON f.id = l.fatura_id
                WHERE l.chat_id = %s AND l.tipo = 'gasto'
                  AND COALESCE(f.mes_referencia, substring(l.criado_em, 1, 7)) = %s
                GROUP BY l.categoria
                ORDER BY total DESC
                """,
                (chat_id, prefixo),
            )
            rows = cur.fetchall()
    total_geral = sum(r[1] for r in rows)
    return total_geral, rows


def ultimos_lancamentos(chat_id: int = None, limite: int = 50):
    with get_conn() as conn:
        with conn.cursor() as cur:
            if chat_id is None:
                cur.execute(
                    """
                    SELECT id, valor, categoria, descricao, tipo, criado_em
                    FROM lancamentos ORDER BY id DESC LIMIT %s
                    """,
                    (limite,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, valor, categoria, descricao, tipo, criado_em
                    FROM lancamentos WHERE chat_id = %s ORDER BY id DESC LIMIT %s
                    """,
                    (chat_id, limite),
                )
            rows = cur.fetchall()
    return rows


def resumo_mes_todos(ano: int, mes: int):
    """
    Resumo agregando todos os chats (uso simples/pessoal).

    Usa o mês de REFERÊNCIA do gasto, não a data em que foi digitado/importado:
    - lançamento com fatura (cartão de crédito): usa faturas.mes_referencia
    - lançamento sem fatura (débito/fixo confirmado): usa o mês de criado_em

    Isso evita que parcelas futuras (ex: parcela 3/12 cuja fatura só fecha
    daqui a vários meses) apareçam como gasto do mês atual só porque foram
    todas cadastradas no sistema hoje.
    """
    prefixo = f"{ano:04d}-{mes:02d}"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.categoria, SUM(l.valor) as total
                FROM lancamentos l
                LEFT JOIN faturas f ON f.id = l.fatura_id
                WHERE l.tipo = 'gasto'
                  AND COALESCE(f.mes_referencia, substring(l.criado_em, 1, 7)) = %s
                GROUP BY l.categoria
                ORDER BY total DESC
                """,
                (prefixo,),
            )
            rows = cur.fetchall()
    total_geral = sum(r[1] for r in rows)
    return total_geral, rows


def historico_mensal(meses: int = 6):
    """
    Total gasto por mês, últimos N meses (todos os chats).

    Mesmo ajuste de resumo_mes_todos: agrupa pelo mês de REFERÊNCIA
    (faturas.mes_referencia quando há fatura, senão criado_em), e não
    pela data em que o lançamento foi digitado/importado no sistema.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COALESCE(f.mes_referencia, substring(l.criado_em, 1, 7)) as mes,
                       SUM(l.valor) as total
                FROM lancamentos l
                LEFT JOIN faturas f ON f.id = l.fatura_id
                WHERE l.tipo = 'gasto'
                GROUP BY mes
                ORDER BY mes DESC
                LIMIT %s
                """,
                (meses,),
            )
            rows = cur.fetchall()
    return list(reversed(rows))


def deletar_lancamento(lancamento_id: int, chat_id: int) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM lancamentos WHERE id = %s AND chat_id = %s",
                (lancamento_id, chat_id),
            )
            apagou = cur.rowcount > 0
        conn.commit()
        return apagou


# ---------------------------------------------------------------------------
# Cartões e faturas
# ---------------------------------------------------------------------------


def _somar_meses(ano: int, mes: int, delta: int):
    """Soma/subtrai meses a um (ano, mes), lidando com virada de ano."""
    indice = (mes - 1) + delta
    novo_ano = ano + indice // 12
    novo_mes = indice % 12 + 1
    return novo_ano, novo_mes


def calcular_mes_referencia(data_lancamento: date, dia_fechamento: int) -> str:
    """
    Decide em qual fatura (mês de referência, formato 'YYYY-MM') um
    lançamento cai, dado o dia de fechamento do cartão.

    Regra: se o lançamento ocorre NO DIA DE FECHAMENTO OU DEPOIS dele,
    cai na fatura do mês seguinte (ela acabou de abrir). Se ocorre ANTES
    do dia de fechamento, cai na fatura do mês corrente.

    Ex.: fechamento dia 20. Compra em 15/dez -> fatura de dezembro.
         Compra em 21/dez -> fatura de janeiro.
    """
    ano, mes = data_lancamento.year, data_lancamento.month

    # normaliza o dia de fechamento para meses mais curtos que o dia informado
    ultimo_dia_mes = calendar.monthrange(ano, mes)[1]
    dia_fechamento_efetivo = min(dia_fechamento, ultimo_dia_mes)

    if data_lancamento.day >= dia_fechamento_efetivo:
        novo_ano, novo_mes = _somar_meses(ano, mes, 1)
    else:
        novo_ano, novo_mes = ano, mes

    return f"{novo_ano:04d}-{novo_mes:02d}"


def criar_cartao(chat_id: int, nome: str, dia_fechamento: int) -> bool:
    """Cadastra um cartão novo. Retorna False se já existir esse nome."""
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO cartoes (chat_id, nome, dia_fechamento) VALUES (%s, %s, %s)",
                    (chat_id, nome, dia_fechamento),
                )
            conn.commit()
            return True
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            return False


def buscar_cartao(chat_id: int, nome: str):
    """Busca um cartão pelo nome (case-insensitive). Retorna (id, nome, dia_fechamento) ou None."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nome, dia_fechamento FROM cartoes
                WHERE chat_id = %s AND lower(nome) = lower(%s)
                """,
                (chat_id, nome),
            )
            row = cur.fetchone()
    return row


def listar_cartoes(chat_id: int):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nome, dia_fechamento FROM cartoes WHERE chat_id = %s ORDER BY nome",
                (chat_id,),
            )
            rows = cur.fetchall()
    return rows


def obter_ou_criar_fatura(cartao_id: int, mes_referencia: str) -> int:
    """
    Retorna o id da fatura daquele cartão/mês, criando-a se não existir.
    Se a fatura já existir mas estiver marcada como paga (ex: o usuário
    pagou adiantado e depois surgiu mais um lançamento do mesmo mês),
    ela é reaberta automaticamente para não duplicar a fatura do mês.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, status FROM faturas WHERE cartao_id = %s AND mes_referencia = %s",
                (cartao_id, mes_referencia),
            )
            row = cur.fetchone()
            if row:
                fatura_id, status = row
                if status == "paga":
                    cur.execute(
                        "UPDATE faturas SET status = 'aberta', data_pagamento = NULL WHERE id = %s",
                        (fatura_id,),
                    )
                    conn.commit()
                return fatura_id
            cur.execute(
                "INSERT INTO faturas (cartao_id, mes_referencia, status) VALUES (%s, %s, 'aberta') RETURNING id",
                (cartao_id, mes_referencia),
            )
            novo_id = cur.fetchone()[0]
        conn.commit()
        return novo_id


def inserir_lancamento_cartao(
    chat_id: int,
    valor: float,
    categoria: str,
    descricao: str,
    cartao_nome: str,
    tipo: str = "gasto",
    parcela_atual: int = None,
    parcela_total: int = None,
):
    """
    Insere um lançamento vinculado à fatura em aberto do cartão informado.
    Se parcela_total > 1, cria essa parcela na fatura corrente E todas as
    parcelas futuras já nas faturas seguintes (mesmo valor cada), todas
    ligadas pelo mesmo grupo_parcela_id.
    Retorna (ok: bool, mensagem: str, mes_referencia: str|None).
    """
    cartao = buscar_cartao(chat_id, cartao_nome)
    if cartao is None:
        return False, f"Não encontrei o cartão '{cartao_nome}'. Cadastre com /novocartao antes.", None

    cartao_id, nome_real, dia_fechamento = cartao
    agora = datetime.now(timezone.utc)
    mes_referencia_inicial = calcular_mes_referencia(agora.date(), dia_fechamento)

    eh_parcelado = parcela_total is not None and parcela_total > 1
    grupo_parcela_id = None
    if eh_parcelado:
        grupo_parcela_id = f"{chat_id}-{cartao_id}-{agora.timestamp()}"

    ano_ref, mes_ref = (int(x) for x in mes_referencia_inicial.split("-"))
    # parcelas RESTANTES a criar a partir de agora (ex: parcela 4 de 8 -> faltam
    # 5: a 4, 5, 6, 7 e 8). Sem isso, criaríamos `parcela_total` parcelas
    # inteiras começando do número atual, ultrapassando o total (bug real
    # encontrado ao popular dados reais: "4/8" criava parcelas até "11/8").
    parcelas_restantes = (parcela_total - parcela_atual + 1) if eh_parcelado else 1
    primeira_parcela = parcela_atual if eh_parcelado else None

    # Resolve (cria se preciso) todas as faturas necessárias ANTES de abrir a
    # conexão de inserção, para manter uma transação por responsabilidade
    # (evita manter uma transação aberta por muito tempo com várias idas ao banco).
    faturas_por_mes = {}
    for i in range(parcelas_restantes):
        ano_i, mes_i = _somar_meses(ano_ref, mes_ref, i)
        mes_referencia_i = f"{ano_i:04d}-{mes_i:02d}"
        faturas_por_mes[i] = (mes_referencia_i, obter_ou_criar_fatura(cartao_id, mes_referencia_i))

    with get_conn() as conn:
        with conn.cursor() as cur:
            for i in range(parcelas_restantes):
                mes_referencia_i, fatura_id = faturas_por_mes[i]
                numero_parcela = (primeira_parcela + i) if eh_parcelado else None
                cur.execute(
                    """
                    INSERT INTO lancamentos
                        (chat_id, valor, categoria, descricao, tipo, criado_em, fatura_id,
                         parcela_atual, parcela_total, grupo_parcela_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        chat_id, valor, categoria, descricao, tipo, agora.isoformat(), fatura_id,
                        numero_parcela, (parcela_total if eh_parcelado else None), grupo_parcela_id,
                    ),
                )
        conn.commit()

    return True, nome_real, mes_referencia_inicial


def listar_faturas_abertas(chat_id: int):
    """Retorna (cartao_nome, mes_referencia, total, fatura_id) para cada fatura em aberto do usuário."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.nome, f.mes_referencia, COALESCE(SUM(l.valor), 0), f.id
                FROM faturas f
                JOIN cartoes c ON c.id = f.cartao_id
                LEFT JOIN lancamentos l ON l.fatura_id = f.id
                WHERE c.chat_id = %s AND f.status = 'aberta'
                GROUP BY f.id, c.nome, f.mes_referencia
                ORDER BY c.nome
                """,
                (chat_id,),
            )
            rows = cur.fetchall()
    return rows


# ---------------------------------------------------------------------------
# Saldo em conta
# ---------------------------------------------------------------------------


def obter_saldo(chat_id: int) -> float:
    """Retorna o saldo atual do chat (0 se nunca foi definido)."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT valor FROM saldo WHERE chat_id = %s", (chat_id,))
            row = cur.fetchone()
    return row[0] if row else 0.0


def definir_saldo(chat_id: int, valor: float):
    """Define o saldo absoluto do chat (usado para ajuste manual)."""
    agora = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO saldo (chat_id, valor, atualizado_em)
                VALUES (%s, %s, %s)
                ON CONFLICT (chat_id) DO UPDATE SET valor = EXCLUDED.valor, atualizado_em = EXCLUDED.atualizado_em
                """,
                (chat_id, valor, agora),
            )
        conn.commit()


def ajustar_saldo(chat_id: int, delta: float):
    """Soma (ou subtrai, se delta negativo) um valor ao saldo atual do chat."""
    agora = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO saldo (chat_id, valor, atualizado_em)
                VALUES (%s, %s, %s)
                ON CONFLICT (chat_id) DO UPDATE
                    SET valor = saldo.valor + EXCLUDED.valor, atualizado_em = EXCLUDED.atualizado_em
                """,
                (chat_id, delta, agora),
            )
        conn.commit()


def obter_saldo_todos() -> float:
    """Soma o saldo de todos os chats (uso simples/pessoal no painel web)."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COALESCE(SUM(valor), 0) FROM saldo")
            row = cur.fetchone()
    return row[0] if row else 0.0


def pagar_fatura(chat_id: int, cartao_nome: str):
    """
    Marca a fatura em aberto do cartão como paga e desconta o valor do saldo.
    Retorna (ok: bool, mensagem: str).
    """
    cartao = buscar_cartao(chat_id, cartao_nome)
    if cartao is None:
        return False, f"Não encontrei o cartão '{cartao_nome}'."

    cartao_id, nome_real, _ = cartao
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, mes_referencia FROM faturas WHERE cartao_id = %s AND status = 'aberta' "
                "ORDER BY mes_referencia LIMIT 1",
                (cartao_id,),
            )
            row = cur.fetchone()
            if row is None:
                return False, f"Não há fatura em aberto para o cartão {nome_real}."

            fatura_id, mes_referencia = row

            cur.execute(
                "SELECT COALESCE(SUM(valor), 0) FROM lancamentos WHERE fatura_id = %s",
                (fatura_id,),
            )
            total_fatura = cur.fetchone()[0]

            agora = datetime.now(timezone.utc).isoformat()
            cur.execute(
                "UPDATE faturas SET status = 'paga', data_pagamento = %s WHERE id = %s",
                (agora, fatura_id),
            )
        conn.commit()

    ajustar_saldo(chat_id, -total_fatura)
    return True, (
        f"Fatura {mes_referencia} do cartão {nome_real} marcada como paga "
        f"(R$ {total_fatura:.2f} descontado do saldo)."
    )


def listar_faturas_pagas(chat_id: int, limite: int = 12):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.nome, f.mes_referencia, COALESCE(SUM(l.valor), 0), f.data_pagamento
                FROM faturas f
                JOIN cartoes c ON c.id = f.cartao_id
                LEFT JOIN lancamentos l ON l.fatura_id = f.id
                WHERE c.chat_id = %s AND f.status = 'paga'
                GROUP BY f.id, c.nome, f.data_pagamento
                ORDER BY f.data_pagamento DESC
                LIMIT %s
                """,
                (chat_id, limite),
            )
            rows = cur.fetchall()
    return rows


def listar_faturas_abertas_todos():
    """
    Mesma coisa que listar_faturas_abertas, mas para todos os chats (uso no painel web).

    Ordenado por mês de referência primeiro (e depois por cartão), para que o
    painel web possa agrupar as faturas em abas por mês em vez de uma lista
    longa misturando todos os cartões e todos os meses futuros juntos.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.nome, f.mes_referencia, COALESCE(SUM(l.valor), 0), f.id
                FROM faturas f
                JOIN cartoes c ON c.id = f.cartao_id
                LEFT JOIN lancamentos l ON l.fatura_id = f.id
                WHERE f.status = 'aberta'
                GROUP BY f.id, c.nome, f.mes_referencia
                ORDER BY f.mes_referencia, c.nome
                """
            )
            rows = cur.fetchall()
    return rows


def listar_faturas_pagas_todos(limite: int = 12):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.nome, f.mes_referencia, COALESCE(SUM(l.valor), 0), f.data_pagamento
                FROM faturas f
                JOIN cartoes c ON c.id = f.cartao_id
                LEFT JOIN lancamentos l ON l.fatura_id = f.id
                WHERE f.status = 'paga'
                GROUP BY f.id, c.nome, f.data_pagamento
                ORDER BY f.data_pagamento DESC
                LIMIT %s
                """,
                (limite,),
            )
            rows = cur.fetchall()
    return rows


# ---------------------------------------------------------------------------
# Recorrentes (fixos e receitas) e pendências
# ---------------------------------------------------------------------------


def _mes_referencia_atual() -> str:
    hoje = datetime.now(timezone.utc).date()
    return f"{hoje.year:04d}-{hoje.month:02d}"


def criar_recorrente(
    chat_id: int, nome: str, valor: float, dia: int, tipo: str, categoria: str = "Outros"
) -> int:
    """
    Cadastra um recorrente (fixo = despesa mensal como aluguel; receita =
    entrada mensal como salário). tipo deve ser 'gasto' ou 'receita'.
    Retorna o id do recorrente criado.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO recorrentes (chat_id, nome, valor, dia, tipo, categoria, ativo)
                VALUES (%s, %s, %s, %s, %s, %s, 1)
                RETURNING id
                """,
                (chat_id, nome, valor, dia, tipo, categoria),
            )
            novo_id = cur.fetchone()[0]
        conn.commit()
        return novo_id


def listar_recorrentes(chat_id: int, tipo: str = None):
    with get_conn() as conn:
        with conn.cursor() as cur:
            if tipo:
                cur.execute(
                    """
                    SELECT id, nome, valor, dia, tipo, categoria FROM recorrentes
                    WHERE chat_id = %s AND tipo = %s AND ativo = 1 ORDER BY dia
                    """,
                    (chat_id, tipo),
                )
            else:
                cur.execute(
                    """
                    SELECT id, nome, valor, dia, tipo, categoria FROM recorrentes
                    WHERE chat_id = %s AND ativo = 1 ORDER BY dia
                    """,
                    (chat_id,),
                )
            rows = cur.fetchall()
    return rows


def criar_pendente_para_recorrente(recorrente_id: int, mes_referencia: str = None) -> int:
    """
    Cria (se ainda não existir) a pendência de um recorrente para o mês dado
    (padrão: mês atual). Idempotente: não duplica se já existir pendência
    para esse recorrente+mês. Retorna o id da pendência (existente ou nova).
    """
    mes_referencia = mes_referencia or _mes_referencia_atual()
    agora = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM pendentes WHERE recorrente_id = %s AND mes_referencia = %s",
                (recorrente_id, mes_referencia),
            )
            row = cur.fetchone()
            if row:
                return row[0]

            cur.execute(
                "SELECT chat_id, nome, valor, tipo, categoria FROM recorrentes WHERE id = %s",
                (recorrente_id,),
            )
            rec = cur.fetchone()
            if rec is None:
                return None
            chat_id, nome, valor, tipo, categoria = rec

            cur.execute(
                """
                INSERT INTO pendentes
                    (chat_id, recorrente_id, nome, valor, categoria, tipo, mes_referencia, status, criado_em)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'pendente', %s)
                RETURNING id
                """,
                (chat_id, recorrente_id, nome, valor, categoria, tipo, mes_referencia, agora),
            )
            novo_id = cur.fetchone()[0]
        conn.commit()
        return novo_id


def listar_pendentes(chat_id: int, status: str = "pendente"):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nome, valor, tipo, categoria, mes_referencia, status
                FROM pendentes
                WHERE chat_id = %s AND status = %s
                ORDER BY mes_referencia, nome
                """,
                (chat_id, status),
            )
            rows = cur.fetchall()
    return rows


def confirmar_pendente(chat_id: int, pendente_id: int):
    """
    Confirma uma pendência: cria o lançamento real (gasto ou receita),
    marca a pendência como 'confirmada' e ajusta o saldo (soma se receita,
    subtrai se gasto).
    Retorna (ok: bool, mensagem: str).
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT nome, valor, categoria, tipo, status FROM pendentes
                WHERE id = %s AND chat_id = %s
                """,
                (pendente_id, chat_id),
            )
            row = cur.fetchone()
            if row is None:
                return False, "Pendência não encontrada."
            nome, valor, categoria, tipo, status = row
            if status == "confirmada":
                return False, f"'{nome}' já estava confirmada."

            agora = datetime.now(timezone.utc).isoformat()
            cur.execute(
                """
                INSERT INTO lancamentos (chat_id, valor, categoria, descricao, tipo, criado_em)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (chat_id, valor, categoria, nome, tipo, agora),
            )
            cur.execute(
                "UPDATE pendentes SET status = 'confirmada', confirmado_em = %s WHERE id = %s",
                (agora, pendente_id),
            )
        conn.commit()

    delta = valor if tipo == "receita" else -valor
    ajustar_saldo(chat_id, delta)
    novo_saldo = obter_saldo(chat_id)

    sinal = "Receita" if tipo == "receita" else "Gasto"
    return True, (
        f"{sinal} confirmado: {nome} — R$ {valor:.2f}\n"
        f"Saldo atual: R$ {novo_saldo:.2f}"
    )


def gerar_pendentes_do_mes(chat_id: int = None, mes_referencia: str = None):
    """
    Garante que todo recorrente ativo tenha uma pendência criada para o mês
    de referência dado (padrão: mês atual). Chamada tanto no cadastro
    inicial quanto, futuramente, por um job periódico de virada de mês.
    """
    mes_referencia = mes_referencia or _mes_referencia_atual()
    with get_conn() as conn:
        with conn.cursor() as cur:
            if chat_id is not None:
                cur.execute(
                    "SELECT id FROM recorrentes WHERE chat_id = %s AND ativo = 1", (chat_id,)
                )
            else:
                cur.execute("SELECT id FROM recorrentes WHERE ativo = 1")
            rows = cur.fetchall()

    criados = []
    for (recorrente_id,) in rows:
        pendente_id = criar_pendente_para_recorrente(recorrente_id, mes_referencia)
        if pendente_id:
            criados.append(pendente_id)
    return criados


def listar_pendentes_todos(status: str = "pendente"):
    """Mesma coisa que listar_pendentes, mas para todos os chats (uso no painel web)."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nome, valor, tipo, categoria, mes_referencia, status
                FROM pendentes
                WHERE status = %s
                ORDER BY mes_referencia, nome
                """,
                (status,),
            )
            rows = cur.fetchall()
    return rows
