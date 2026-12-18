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
import time

from db import init_db

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


def _rodar_bot_uma_vez():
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


def rodar_bot():
    """
    Supervisor da thread do bot: se o polling cair por qualquer exceção
    não tratada (rede, Telegram, bug), a thread do Python morre
    silenciosamente e o painel web continua de pé sem o bot responder a
    nada — foi exatamente isso que aconteceu em produção (bot parou de
    responder comandos sem nenhum log de erro). Para não depender de um
    redeploy manual toda vez que isso acontecer, capturamos a exceção,
    logamos o traceback completo e reiniciamos o polling automaticamente
    após uma pausa curta.
    """
    while True:
        try:
            _rodar_bot_uma_vez()
            logger.warning("run_polling encerrou sem exceção. Reiniciando em 5s...")
        except Exception:
            logger.exception("Bot caiu com uma exceção. Reiniciando em 5s...")
        time.sleep(5)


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
