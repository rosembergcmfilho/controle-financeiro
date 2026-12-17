"""
Bot de Telegram para controle financeiro pessoal.

Comandos:
  /start   - mensagem de boas-vindas
  /resumo  - resumo do mês atual por categoria
  /ultimos - últimos 10 lançamentos
  /apagar <id> - apaga um lançamento pelo id (mostrado em /ultimos)
  /ajuda   - instruções de uso

Mensagem comum (texto): interpretada como lançamento.
  Ex: "50 mercado" | "gastei 80 reais de luz" | "recebi 1200 salario"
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
    resumo_mes,
    ultimos_lancamentos,
    deletar_lancamento,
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
        "  • recebi 1200 salario\n\n"
        "Comandos úteis:\n"
        "/resumo - resumo do mês\n"
        "/ultimos - últimos lançamentos\n"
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
        "/apagar 7 - remove o lançamento de id 7 (veja o id em /ultimos)"
    )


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


async def mensagem_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    texto = update.message.text

    dados = parse_mensagem(texto)
    if dados is None:
        await update.message.reply_text(
            "Não encontrei um valor na sua mensagem. Tente algo como: 50 mercado"
        )
        return

    inserir_lancamento(
        chat_id=chat_id,
        valor=dados["valor"],
        categoria=dados["categoria"],
        descricao=dados["descricao"],
        tipo=dados["tipo"],
    )

    sinal = "+" if dados["tipo"] == "receita" else ""
    await update.message.reply_text(
        f"✅ Registrado: {sinal}R$ {dados['valor']:.2f} — {dados['categoria']} — {dados['descricao']}"
    )


async def audio_recebido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Por enquanto eu só entendo mensagens em texto 🙂\n"
        "Digite o valor e a descrição, ex: 50 mercado"
    )


def main():
    if not TELEGRAM_TOKEN:
        raise RuntimeError(
            "Defina a variável de ambiente TELEGRAM_TOKEN com o token do seu bot "
            "(obtido no @BotFather)."
        )

    init_db()

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ajuda", ajuda))
    app.add_handler(CommandHandler("resumo", resumo))
    app.add_handler(CommandHandler("ultimos", ultimos))
    app.add_handler(CommandHandler("apagar", apagar))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, audio_recebido))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, mensagem_texto))

    logger.info("Bot iniciado. Aguardando mensagens...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
