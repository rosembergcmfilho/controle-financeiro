"""
Ponto de entrada único: sobe o painel web (Flask) e o bot do Telegram
juntos no mesmo processo. É isso que o Render vai executar.

O Render free tier só mantém o serviço "vivo" se ele escutar numa porta
HTTP — por isso o painel roda na thread principal e o bot roda em
background numa thread separada.
"""

import asyncio
import logging
import os
import threading

from db import init_db

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


def rodar_bot():
    # run_polling precisa de um event loop asyncio associado à thread atual.
    # Como esta função roda numa thread secundária (não a principal), o
    # Python não cria esse loop automaticamente — criamos e registramos
    # um manualmente antes de tudo.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    from telegram.ext import Application, CommandHandler, MessageHandler, filters
    from telegram import Update
    import bot as bot_module

    app = Application.builder().token(bot_module.TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", bot_module.start))
    app.add_handler(CommandHandler("ajuda", bot_module.ajuda))
    app.add_handler(CommandHandler("resumo", bot_module.resumo))
    app.add_handler(CommandHandler("ultimos", bot_module.ultimos))
    app.add_handler(CommandHandler("apagar", bot_module.apagar))
    app.add_handler(CommandHandler("novocartao", bot_module.novocartao))
    app.add_handler(CommandHandler("cartoes", bot_module.cartoes))
    app.add_handler(CommandHandler("faturas", bot_module.faturas))
    app.add_handler(CommandHandler("pagar", bot_module.pagar))
    app.add_handler(CommandHandler("novofixo", bot_module.novofixo))
    app.add_handler(CommandHandler("novorecorrente", bot_module.novorecorrente))
    app.add_handler(CommandHandler("fixos", bot_module.fixos))
    app.add_handler(CommandHandler("pendentes", bot_module.pendentes))
    app.add_handler(CommandHandler("confirmar", bot_module.confirmar))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, bot_module.audio_recebido))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot_module.mensagem_texto))

    logger.info("Bot do Telegram iniciado (polling)...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, close_loop=False, stop_signals=None)


def main():
    init_db()

    if not os.environ.get("TELEGRAM_TOKEN"):
        logger.warning(
            "TELEGRAM_TOKEN não definido — o bot não vai iniciar, só o painel web."
        )
    else:
        thread_bot = threading.Thread(target=rodar_bot, daemon=True)
        thread_bot.start()

    from painel import app as flask_app

    porta = int(os.environ.get("PORT", 5000))
    logger.info(f"Painel web iniciado na porta {porta}...")
    flask_app.run(host="0.0.0.0", port=porta, debug=False)


if __name__ == "__main__":
    main()
