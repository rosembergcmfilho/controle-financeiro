"""
Bot de Telegram para controle financeiro pessoal.

Comandos:
  /start   - mensagem de boas-vindas
  /resumo  - resumo do mês atual por categoria
  /ultimos - últimos 10 lançamentos
  /apagar <id> - apaga um lançamento pelo id (mostrado em /ultimos)
  /novocartao <nome> <dia_fechamento> - cadastra um cartão de crédito
  /cartoes - lista os cartões cadastrados
  /faturas - lista as faturas em aberto (total de cada cartão)
  /pagar <cartao> - marca a fatura em aberto do cartão como paga
  /novofixo <nome> <valor> <dia> - cadastra um débito fixo mensal
  /novorecorrente <nome> <valor> <dia> - cadastra uma receita recorrente mensal
  /fixos - lista os débitos fixos e receitas recorrentes cadastrados
  /pendentes - lista pendências (fixos/receitas aguardando confirmação)
  /confirmar <id> - confirma uma pendência (lança como gasto/receita real)
  /saldo - mostra o saldo atual em conta
  /ajustarsaldo <valor> - define o saldo atual para um valor exato
  /ajuda   - instruções de uso

Mensagem comum (texto): interpretada como lançamento.
  Ex: "50 mercado" | "gastei 80 reais de luz" | "recebi 1200 salario"
  Para vincular a um cartão: "50 mercado cartao nubank"
  Para parcelar: "114,50 luva boxe cartao nubank parcela 1/2"
"""

import logging
import os
from datetime import datetime, timezone

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from db import (
    init_db,
    inserir_lancamento,
    inserir_lancamento_cartao,
    resumo_mes,
    ultimos_lancamentos,
    deletar_lancamento,
    criar_cartao,
    listar_cartoes,
    listar_faturas_abertas,
    listar_faturas_pagas,
    pagar_fatura,
    criar_recorrente,
    listar_recorrentes,
    listar_pendentes,
    confirmar_pendente,
    gerar_pendentes_do_mes,
    obter_saldo,
    definir_saldo,
)
from parser import parse_mensagem

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Oi! Eu sou seu bot de controle financeiro. 💰\n\n"
        "É só me mandar uma mensagem como:\n"
        "  • 50 mercado\n"
        "  • gastei 80 reais de luz\n"
        "  • recebi 1200 salario\n"
        "  • 50 mercado cartao nubank\n"
        "  • 114,50 luva boxe cartao nubank parcela 1/2\n\n"
        "Comandos úteis:\n"
        "/resumo - resumo do mês\n"
        "/ultimos - últimos lançamentos\n"
        "/cartoes - seus cartões cadastrados\n"
        "/faturas - faturas em aberto\n"
        "/pendentes - fixos e receitas aguardando confirmação\n"
        "/ajuda - mais detalhes"
    )


async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Como registrar:\n"
        "Mande o valor e uma descrição em qualquer ordem. Eu identifico "
        "automaticamente a categoria (mercado, luz, uber, etc.) pela "
        "palavra usada. Se não reconhecer, cai em 'Outros'.\n\n"
        "Para marcar como receita (entrada), use palavras como "
        "'recebi', 'ganhei' ou 'salario'.\n\n"
        "/apagar 7 - remove o lançamento de id 7 (veja o id em /ultimos)\n\n"
        "*Cartões de crédito:*\n"
        "/novocartao nubank 20 - cadastra o cartão Nubank com fechamento dia 20\n"
        "50 mercado cartao nubank - lança o gasto na fatura em aberto do cartão\n"
        "114,50 luva boxe cartao nubank parcela 1/2 - lança já criando as 2 parcelas, "
        "uma em cada fatura seguinte\n"
        "/cartoes - lista seus cartões\n"
        "/faturas - lista as faturas em aberto, com total de cada uma\n"
        "/pagar nubank - marca a fatura em aberto do Nubank como paga\n\n"
        "*Fixos e receitas recorrentes:*\n"
        "/novofixo aluguel 1000 10 - cadastra um débito fixo mensal (nome, valor, dia)\n"
        "/novorecorrente salario 1100 5 - cadastra uma receita recorrente mensal\n"
        "/fixos - lista seus fixos e receitas recorrentes\n"
        "/pendentes - lista o que está aguardando sua confirmação\n"
        "/confirmar 3 - confirma a pendência #3, lançando-a como gasto/receita real\n\n"
        "*Saldo em conta:*\n"
        "/saldo - mostra o saldo atual\n"
        "/ajustarsaldo 1500 - define o saldo atual para esse valor exato\n"
        "O saldo sobe/desce sozinho sempre que você confirma uma pendência "
        "(/confirmar) ou marca uma fatura como paga (/pagar)",
        parse_mode=ParseMode.MARKDOWN,
    )


async def novocartao(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if len(context.args) < 2:
        await update.message.reply_text(
            "Use assim: /novocartao nubank 20\n"
            "(nome do cartão + dia do mês em que a fatura fecha)"
        )
        return

    nome = context.args[0]
    try:
        dia_fechamento = int(context.args[1])
    except ValueError:
        await update.message.reply_text("O dia de fechamento precisa ser um número, ex: /novocartao nubank 20")
        return

    if not (1 <= dia_fechamento <= 31):
        await update.message.reply_text("O dia de fechamento deve estar entre 1 e 31.")
        return

    ok = criar_cartao(chat_id, nome, dia_fechamento)
    if ok:
        await update.message.reply_text(f"✅ Cartão {nome} cadastrado (fecha dia {dia_fechamento}).")
    else:
        await update.message.reply_text(f"Já existe um cartão chamado '{nome}'.")


async def cartoes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    rows = listar_cartoes(chat_id)
    if not rows:
        await update.message.reply_text(
            "Você ainda não tem cartões cadastrados. Use /novocartao nubank 20 para criar um."
        )
        return

    linhas = ["*Seus cartões:*"]
    for _, nome, dia_fechamento in rows:
        linhas.append(f"• {nome} — fecha dia {dia_fechamento}")
    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def faturas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    abertas = listar_faturas_abertas(chat_id)
    if not abertas:
        await update.message.reply_text("Nenhuma fatura em aberto no momento.")
        return

    linhas = ["*Faturas em aberto:*"]
    for nome_cartao, mes_referencia, total, _ in abertas:
        linhas.append(f"• {nome_cartao} ({mes_referencia}): R$ {total:.2f}")
    linhas.append("\nUse /pagar <cartao> para marcar uma fatura como paga.")
    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def pagar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Use assim: /pagar nubank")
        return

    nome_cartao = context.args[0]
    ok, msg = pagar_fatura(chat_id, nome_cartao)
    emoji = "✅" if ok else "⚠️"
    await update.message.reply_text(f"{emoji} {msg}")


def _parse_novo_recorrente_args(args):
    """Extrai (nome, valor, dia) de /novofixo e /novorecorrente. Levanta ValueError se inválido."""
    if len(args) < 3:
        raise ValueError("faltam argumentos")
    nome = args[0]
    valor = float(args[1].replace(",", "."))
    dia = int(args[2])
    if valor <= 0:
        raise ValueError("valor deve ser positivo")
    if not (1 <= dia <= 31):
        raise ValueError("dia deve estar entre 1 e 31")
    return nome, valor, dia


async def novofixo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    try:
        nome, valor, dia = _parse_novo_recorrente_args(context.args)
    except (ValueError, IndexError):
        await update.message.reply_text(
            "Use assim: /novofixo aluguel 1000 10\n(nome + valor + dia do mês)"
        )
        return

    criar_recorrente(chat_id, nome, valor, dia, tipo="gasto", categoria="Contas")
    await update.message.reply_text(
        f"✅ Fixo cadastrado: {nome} — R$ {valor:.2f} — todo dia {dia}.\n"
        f"Vai aparecer em /pendentes para você confirmar quando quiser."
    )


async def novorecorrente(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    try:
        nome, valor, dia = _parse_novo_recorrente_args(context.args)
    except (ValueError, IndexError):
        await update.message.reply_text(
            "Use assim: /novorecorrente salario 1100 5\n(nome + valor + dia do mês)"
        )
        return

    criar_recorrente(chat_id, nome, valor, dia, tipo="receita", categoria="Renda")
    await update.message.reply_text(
        f"✅ Receita recorrente cadastrada: {nome} — R$ {valor:.2f} — todo dia {dia}.\n"
        f"Vai aparecer em /pendentes para você confirmar quando receber."
    )


async def fixos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    rows = listar_recorrentes(chat_id)
    if not rows:
        await update.message.reply_text(
            "Você ainda não tem fixos ou receitas recorrentes cadastrados.\n"
            "Use /novofixo ou /novorecorrente para criar."
        )
        return

    fixos_rows = [r for r in rows if r[4] == "gasto"]
    receitas_rows = [r for r in rows if r[4] == "receita"]

    linhas = []
    if fixos_rows:
        linhas.append("*Débitos fixos:*")
        for _, nome, valor, dia, _, _ in fixos_rows:
            linhas.append(f"• {nome} — R$ {valor:.2f} — dia {dia}")
    if receitas_rows:
        if linhas:
            linhas.append("")
        linhas.append("*Receitas recorrentes:*")
        for _, nome, valor, dia, _, _ in receitas_rows:
            linhas.append(f"• {nome} — R$ {valor:.2f} — dia {dia}")

    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def pendentes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    # garante que os recorrentes ativos tenham pendência gerada para o mês atual
    gerar_pendentes_do_mes(chat_id)

    rows = listar_pendentes(chat_id)
    if not rows:
        await update.message.reply_text("Nenhuma pendência no momento. 🎉")
        return

    linhas = ["*Pendências aguardando confirmação:*"]
    for id_, nome, valor, tipo, categoria, mes_referencia, _ in rows:
        sinal = "+" if tipo == "receita" else "-"
        linhas.append(f"`#{id_}` {sinal}R$ {valor:.2f} — {nome} ({mes_referencia})")
    linhas.append("\nUse /confirmar <id> quando o pagamento/recebimento acontecer de verdade.")
    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def confirmar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Use assim: /confirmar 3 (veja o id em /pendentes)")
        return

    try:
        pendente_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Id inválido. Use um número, ex: /confirmar 3")
        return

    ok, msg = confirmar_pendente(chat_id, pendente_id)
    emoji = "✅" if ok else "⚠️"
    await update.message.reply_text(f"{emoji} {msg}")


async def resumo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    agora = datetime.now(timezone.utc)
    total, categorias = resumo_mes(chat_id, agora.year, agora.month)

    if not categorias:
        await update.message.reply_text("Nenhum gasto registrado este mês ainda.")
        return

    linhas = [f"*Resumo de {agora.month:02d}/{agora.year}*", f"Total gasto: R$ {total:.2f}", ""]
    for nome, valor in categorias:
        linhas.append(f"{nome}: R$ {valor:.2f}")

    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def ultimos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    rows = ultimos_lancamentos(chat_id=chat_id, limite=10)

    if not rows:
        await update.message.reply_text("Nenhum lançamento registrado ainda.")
        return

    linhas = ["*Últimos lançamentos:*"]
    for id_, valor, categoria, descricao, tipo, criado_em in rows:
        sinal = "+" if tipo == "receita" else "-"
        data = criado_em[:10]
        linhas.append(f"`#{id_}` {data} {sinal}R$ {valor:.2f} — {categoria} ({descricao})")

    linhas.append("\nUse /apagar <id> para remover um lançamento.")
    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def apagar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Use assim: /apagar 7 (o número é o id mostrado em /ultimos)")
        return

    try:
        lancamento_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Id inválido. Use um número, ex: /apagar 7")
        return

    ok = deletar_lancamento(lancamento_id, chat_id)
    if ok:
        await update.message.reply_text(f"Lançamento #{lancamento_id} removido.")
    else:
        await update.message.reply_text("Não encontrei esse lançamento (ou ele não é seu).")


async def saldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    valor = obter_saldo(chat_id)
    await update.message.reply_text(f"💰 Saldo atual: R$ {valor:.2f}")


async def ajustarsaldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text(
            "Use assim: /ajustarsaldo 1500.00 (define o saldo atual para esse valor exato)"
        )
        return

    texto_valor = context.args[0].replace(",", ".")
    try:
        novo_valor = float(texto_valor)
    except ValueError:
        await update.message.reply_text("Valor inválido. Use um número, ex: /ajustarsaldo 1500.00")
        return

    definir_saldo(chat_id, novo_valor)
    await update.message.reply_text(f"💰 Saldo ajustado para R$ {novo_valor:.2f}")


async def mensagem_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    texto = update.message.text

    dados = parse_mensagem(texto)
    if dados is None:
        await update.message.reply_text(
            "Não encontrei um valor na sua mensagem. Tente algo como: 50 mercado"
        )
        return

    sinal = "+" if dados["tipo"] == "receita" else ""

    if dados["cartao"]:
        ok, resultado, mes_referencia = inserir_lancamento_cartao(
            chat_id=chat_id,
            valor=dados["valor"],
            categoria=dados["categoria"],
            descricao=dados["descricao"],
            cartao_nome=dados["cartao"],
            tipo=dados["tipo"],
            parcela_atual=dados.get("parcela_atual"),
            parcela_total=dados.get("parcela_total"),
        )
        if not ok:
            # 'resultado' aqui é a mensagem de erro (cartão não encontrado)
            await update.message.reply_text(f"⚠️ {resultado}")
            return

        if dados.get("parcela_total"):
            await update.message.reply_text(
                f"✅ Registrado: {sinal}R$ {dados['valor']:.2f} — {dados['categoria']} — "
                f"{dados['descricao']} — cartão {resultado} — parcela {dados['parcela_atual']}/"
                f"{dados['parcela_total']} (a partir da fatura {mes_referencia}, demais parcelas "
                f"já criadas nas faturas seguintes)"
            )
            return

        await update.message.reply_text(
            f"✅ Registrado: {sinal}R$ {dados['valor']:.2f} — {dados['categoria']} — "
            f"{dados['descricao']} — cartão {resultado} (fatura {mes_referencia})"
        )
        return

    inserir_lancamento(
        chat_id=chat_id,
        valor=dados["valor"],
        categoria=dados["categoria"],
        descricao=dados["descricao"],
        tipo=dados["tipo"],
    )

    await update.message.reply_text(
        f"✅ Registrado: {sinal}R$ {dados['valor']:.2f} — {dados['categoria']} — {dados['descricao']}"
    )


async def audio_recebido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Por enquanto eu só entendo mensagens em texto 🙂\n"
        "Digite o valor e a descrição, ex: 50 mercado"
    )


def criar_app():
    """
    Monta o Application do telegram com todos os handlers registrados.
    Única fonte de verdade da lista de comandos: usada tanto ao rodar
    bot.py sozinho (modo antigo/local) quanto por main.py (modo produção,
    bot + painel web no mesmo processo). Nunca duplique essa lista em
    outro lugar — um comando novo só precisa ser adicionado aqui.
    """
    if not TELEGRAM_TOKEN:
        raise RuntimeError(
            "Defina a variável de ambiente TELEGRAM_TOKEN com o token do seu bot "
            "(obtido no @BotFather)."
        )

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ajuda", ajuda))
    app.add_handler(CommandHandler("resumo", resumo))
    app.add_handler(CommandHandler("ultimos", ultimos))
    app.add_handler(CommandHandler("apagar", apagar))
    app.add_handler(CommandHandler("novocartao", novocartao))
    app.add_handler(CommandHandler("cartoes", cartoes))
    app.add_handler(CommandHandler("faturas", faturas))
    app.add_handler(CommandHandler("pagar", pagar))
    app.add_handler(CommandHandler("novofixo", novofixo))
    app.add_handler(CommandHandler("novorecorrente", novorecorrente))
    app.add_handler(CommandHandler("fixos", fixos))
    app.add_handler(CommandHandler("pendentes", pendentes))
    app.add_handler(CommandHandler("confirmar", confirmar))
    app.add_handler(CommandHandler("saldo", saldo))
    app.add_handler(CommandHandler("ajustarsaldo", ajustarsaldo))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, audio_recebido))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, mensagem_texto))

    return app


def main():
    init_db()
    app = criar_app()
    logger.info("Bot iniciado. Aguardando mensagens...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
