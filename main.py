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

    from telegram import Update
    import bot as bot_module

    # Única fonte de verdade dos comandos: bot.criar_app(). Nunca duplique
    # a lista de handlers aqui — um comando novo adicionado em bot.py já
    # fica disponível em produção automaticamente.
    app = bot_module.criar_app()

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
