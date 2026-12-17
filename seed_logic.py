"""
Lógica de seed dos dados financeiros reais do Berg (cartões, lançamentos em
aberto, fixos e receitas recorrentes), conforme passado em conversa no dia
2026-12-17.

Usado tanto pelo script standalone `seed_dados_reais.py` quanto pela rota
temporária /admin/seed em painel.py. Idempotente na parte de cartões e
recorrentes (criar_cartao/criar_recorrente não duplicam), mas os LANÇAMENTOS
de compra (inserir_lancamento_cartao) e as PENDÊNCIAS de um mês já existente
podem duplicar se rodado duas vezes para o mesmo chat_id — por isso o
`already_seeded` abaixo verifica se o chat_id já tem cartões cadastrados
antes de inserir qualquer lançamento.
"""

import db


def already_seeded(chat_id: int) -> bool:
    """True se esse chat_id já tem pelo menos um cartão cadastrado."""
    return len(db.listar_cartoes(chat_id)) > 0


def rodar_seed(chat_id: int) -> str:
    """Executa o seed completo para chat_id e retorna um log em texto."""
    linhas = []

    def log(msg=""):
        linhas.append(msg)

    db.init_db()

    cartoes = {
        "santander": 5,
        "mercadopago": 15,
        "mercadopagomae": 1,
        "neon": 1,
        "nubank": 21,
        "hiper": 1,
    }

    log("--- Cadastrando cartões ---")
    for nome, dia_fechamento in cartoes.items():
        ok = db.criar_cartao(chat_id, nome, dia_fechamento)
        log(f"  {nome} (fecha dia {dia_fechamento}): {'criado' if ok else 'já existia'}")

    lancamentos_por_cartao = {
        "santander": [
            (64.47, "Curso", "Educação", 3, 12),
            (114.50, "Luva boxe", "Lazer", 1, 2),
            (11.43, "99pop", "Transporte", None, None),
        ],
        "mercadopago": [
            (3.00, "99pop", "Transporte", None, None),
            (23.90, "Spotify", "Lazer", None, None),
            (80.00, "Complemento passagem chile", "Lazer", 1, 10),
            (29.74, "99pop", "Transporte", None, None),
            (18.10, "99pop", "Transporte", None, None),
            (6.75, "99pop", "Transporte", None, None),
            (8.20, "99pop", "Transporte", None, None),
            (7.86, "Meta App whatsapp", "Outros", None, None),
            (27.10, "Shopee", "Outros", None, None),
            (84.48, "Shopee", "Outros", 1, 2),
            (39.10, "99pop", "Transporte", None, None),
            (6.63, "99pop", "Transporte", None, None),
            (12.46, "curso corrida e treino", "Educação", 3, 3),
            (155.22, "Mercado Livre microfone", "Outros", 3, 3),
        ],
        "mercadopagomae": [
            (276.86, "Empréstimo", "Outros", 4, 8),
            (281.50, "Viagem maragogi", "Lazer", 3, 6),
        ],
        "neon": [
            (54.90, "Curso", "Educação", 6, 12),
        ],
        "nubank": [
            (57.48, "Ifood", "Alimentação", None, None),
            (46.15, "Ifood", "Alimentação", None, None),
            (86.70, "Mercado", "Alimentação", None, None),
            (51.97, "Ifood", "Alimentação", None, None),
            (26.17, "Ifood", "Alimentação", None, None),
            (5.30, "99pop", "Transporte", None, None),
            (3.40, "99pop", "Transporte", None, None),
            (14.80, "99pop", "Transporte", None, None),
            (9.20, "99pop", "Transporte", None, None),
        ],
        "hiper": [
            (4.50, "Apple fixo", "Outros", None, None),
            (5.90, "Ifood plano fixo", "Alimentação", None, None),
            (120.00, "claude fixo", "Outros", None, None),
        ],
    }

    log("\n--- Lançando compras em aberto (com parcelamento quando aplicável) ---")
    total_lancamentos = 0
    for cartao_nome, itens in lancamentos_por_cartao.items():
        for valor, descricao, categoria, p_atual, p_total in itens:
            ok, resultado, mes_ref = db.inserir_lancamento_cartao(
                chat_id=chat_id,
                valor=valor,
                categoria=categoria,
                descricao=descricao,
                cartao_nome=cartao_nome,
                tipo="gasto",
                parcela_atual=p_atual,
                parcela_total=p_total,
            )
            parcela_info = f" [parcela {p_atual}/{p_total}]" if p_total else ""
            if ok:
                log(f"  OK {cartao_nome}: R$ {valor:.2f} — {descricao}{parcela_info} -> fatura {mes_ref}")
                total_lancamentos += 1
            else:
                log(f"  ERRO {cartao_nome}: R$ {valor:.2f} — {descricao} -> {resultado}")

    fixos = [
        ("aluguel", 1000.00, 10),
        ("faculdade", 156.00, 15),
        ("internet", 80.00, 10),
        ("celular", 80.00, 15),
        ("energia", 150.00, 20),
    ]

    log("\n--- Cadastrando débitos fixos ---")
    for nome, valor, dia in fixos:
        rec_id = db.criar_recorrente(chat_id, nome, valor, dia, tipo="gasto", categoria="Contas")
        log(f"  {nome}: R$ {valor:.2f} — dia {dia} (recorrente #{rec_id})")

    receitas = [
        ("salario + gratificacao variavel", 1100.00),
        ("quinzena", 800.00),
        ("gratificacao neos", 1000.00),
        ("gratificacao amelia", 803.00),
        ("gratificacao luciana", 369.00),
        ("alimentacao", 455.00),
        ("contabilidade", 150.00),
        ("contabilidade vinny", 214.00),
        ("gratificacao auxilio", 375.00),
    ]

    log("\n--- Cadastrando receitas recorrentes ---")
    for nome, valor in receitas:
        rec_id = db.criar_recorrente(chat_id, nome, valor, dia=5, tipo="receita", categoria="Renda")
        log(f"  {nome}: R$ {valor:.2f} (recorrente #{rec_id})")

    log("\n--- Gerando pendências de 2026-12 ---")
    criados = db.gerar_pendentes_do_mes(chat_id, "2026-12")
    log(f"  {len(criados)} pendências criadas.")

    log("\n=== RESUMO ===")
    log(f"Cartões cadastrados: {len(cartoes)}")
    log(f"Lançamentos de compras (incl. parcelas futuras): {total_lancamentos} chamadas de inserção")
    log(f"Débitos fixos cadastrados: {len(fixos)}")
    log(f"Receitas recorrentes cadastradas: {len(receitas)}")
    log(f"Pendências geradas para 2026-12: {len(criados)}")

    abertas = db.listar_faturas_abertas(chat_id)
    log(f"\nFaturas em aberto após seed ({len(abertas)}):")
    for nome_cartao, mes_ref, total, _id in abertas:
        log(f"  {nome_cartao} ({mes_ref}): R$ {total:.2f}")

    pendentes = db.listar_pendentes(chat_id)
    log(f"\nPendências aguardando confirmação ({len(pendentes)}):")
    for id_, nome, valor, tipo, categoria, mes_ref, status in pendentes:
        sinal = "+" if tipo == "receita" else "-"
        log(f"  #{id_} {sinal}R$ {valor:.2f} — {nome} ({mes_ref})")

    return "\n".join(linhas)
